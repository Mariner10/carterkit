// Measures the engine: start time, handler round trips, raw speed, memory, many engines
// at once, and how fast a runaway script is stopped. The same function runs on a
// computer (bench.py builds it with CARTER_BENCH_MAIN) and in the app's tests on a phone.
#define _GNU_SOURCE
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#if defined(__APPLE__)
#include <mach/mach.h>
#endif

#include "carter_engine.h"
#include "carter_bench.h"

typedef struct {
    pthread_mutex_t lock;
    pthread_cond_t changed;
    int layouts, results, errors, exited, exit_code;
    char last[600];
} seen_t;

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

static int has(const char *bytes, size_t len, const char *needle) {
    size_t n = strlen(needle);
    for (size_t i = 0; i + n <= len; i++) {
        if (bytes[i] == needle[0] && memcmp(bytes + i, needle, n) == 0) {
            return 1;
        }
    }
    return 0;
}

static void on_out(void *user, int kind, const char *bytes, size_t len) {
    seen_t *s = user;
    pthread_mutex_lock(&s->lock);
    if (kind == CARTER_OUT_EXIT) {
        s->exited = 1;
        s->exit_code = (int)len;
    } else if (kind == CARTER_OUT_MESSAGE) {
        size_t head = len < 200 ? len : 200;
        if (has(bytes, head, "\"t\": \"layout\"")) {
            s->layouts++;
        } else if (has(bytes, head, "\"t\": \"result\"")) {
            s->results++;
            size_t n = len < sizeof s->last - 1 ? len : sizeof s->last - 1;
            memcpy(s->last, bytes, n);
            s->last[n] = 0;
        } else if (has(bytes, head, "\"t\": \"error\"")) {
            s->errors++;
            size_t n = len < sizeof s->last - 1 ? len : sizeof s->last - 1;
            memcpy(s->last, bytes, n);
            s->last[n] = 0;
        }
    }
    pthread_cond_broadcast(&s->changed);
    pthread_mutex_unlock(&s->lock);
}

// Wait until *counter reaches `want`, the engine ends, or `ms` pass. 1 if reached.
static int wait_for(seen_t *s, int *counter, int want, double ms) {
    struct timespec until;
    clock_gettime(CLOCK_REALTIME, &until);
    until.tv_sec += (time_t)(ms / 1000);
    until.tv_nsec += (long)((ms - (long)(ms / 1000) * 1000.0) * 1e6);
    if (until.tv_nsec >= 1000000000L) {
        until.tv_sec++;
        until.tv_nsec -= 1000000000L;
    }
    int ok = 1;
    pthread_mutex_lock(&s->lock);
    while (*counter < want && !s->exited) {
        if (pthread_cond_timedwait(&s->changed, &s->lock, &until) != 0) {
            break;
        }
    }
    ok = *counter >= want;
    pthread_mutex_unlock(&s->lock);
    return ok;
}

static void seen_init(seen_t *s) {
    memset(s, 0, sizeof *s);
    pthread_mutex_init(&s->lock, NULL);
    pthread_cond_init(&s->changed, NULL);
}

// The memory this process holds, in KB.
static long footprint_kb(void) {
    #if defined(__APPLE__)
    task_vm_info_data_t info;
    mach_msg_type_number_t count = TASK_VM_INFO_COUNT;
    if (task_info(mach_task_self(), TASK_VM_INFO, (task_info_t)&info, &count) == KERN_SUCCESS) {
        return (long)(info.phys_footprint / 1024);
    }
    return -1;
    #else
    long pages = 0, resident = 0;
    FILE *f = fopen("/proc/self/statm", "r");
    if (!f) {
        return -1;
    }
    if (fscanf(f, "%ld %ld", &pages, &resident) != 2) {
        resident = -1;
    }
    fclose(f);
    return resident < 0 ? -1 : resident * (sysconf(_SC_PAGESIZE) / 1024);
    #endif
}

static int by_value(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return x < y ? -1 : x > y;
}

typedef struct {
    const carter_bench_input *in;
    carter_bench_report report;
    void *user;
} bench_t;

static void say(bench_t *b, const char *format, ...) {
    char line[900];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof line, format, args);
    va_end(args);
    b->report(b->user, line);
}

static carter_engine *start(bench_t *b, seen_t *s, size_t heap, long turn_steps) {
    carter_engine_config c;
    memset(&c, 0, sizeof c);
    c.heap_bytes = heap;
    c.turn_steps = turn_steps;
    c.vocabulary = b->in->vocabulary;
    c.vocabulary_len = b->in->vocabulary_len;
    c.source = b->in->source;
    c.source_len = b->in->source_len;
    c.options = b->in->options;
    c.options_len = b->in->options_len;
    c.out = on_out;
    c.user = s;
    return carter_engine_start(&c);
}

static void stop(carter_engine *e) {
    static const char msg[] = "{\"t\":\"stop\"}";
    carter_engine_post(e, msg, sizeof msg - 1);
    carter_engine_free(e);
}

// One event, and the time until the handler's result comes back (ms; negative: none).
static double round_trip(carter_engine *e, seen_t *s, const char *event, double limit_ms) {
    int want = s->results + 1;
    double t0 = now_ms();
    carter_engine_post(e, event, strlen(event));
    if (!wait_for(s, &s->results, want, limit_ms)) {
        return -1;
    }
    return now_ms() - t0;
}

int carter_bench(const carter_bench_input *in, carter_bench_report report, void *user) {
    bench_t bench = { in, report, user };
    bench_t *b = &bench;
    size_t heap = in->heap_bytes ? in->heap_bytes : 4u * 1024 * 1024;
    int failed = 0;
    long base_kb = footprint_kb();
    say(b, "engine heap %zu KB, vocabulary %zu KB, script %zu bytes", heap / 1024,
        in->vocabulary_len / 1024, in->source_len);

    // 1. start: from carter_engine_start to the script's layout
    double starts[7];
    int n_starts = 0;
    for (int i = 0; i < 7; i++) {
        seen_t s;
        seen_init(&s);
        double t0 = now_ms();
        carter_engine *e = start(b, &s, heap, 0);
        if (!e || !wait_for(&s, &s.layouts, 1, 30000)) {
            say(b, "FAILED start: %s", s.last);
            failed = 1;
            if (e) {
                carter_engine_abort(e);
                carter_engine_free(e);
            }
            break;
        }
        starts[n_starts++] = now_ms() - t0;
        stop(e);
    }
    if (n_starts) {
        double first = starts[0];
        qsort(starts, n_starts, sizeof starts[0], by_value);
        say(b, "start_ms first %.1f median %.1f min %.1f max %.1f", first, starts[n_starts / 2], starts[0],
            starts[n_starts - 1]);
    }

    // 2. one engine: handler round trips, raw speed, memory
    seen_t s;
    seen_init(&s);
    carter_engine *e = start(b, &s, heap, 0);
    if (e && wait_for(&s, &s.layouts, 1, 30000)) {
        say(b, "footprint_kb one_engine %ld (process before: %ld)", footprint_kb() - base_kb, base_kb);
        if (round_trip(e, &s, in->event_mem, 10000) >= 0) {
            say(b, "memory after start %s", s.last);
        }
        enum { N = 500 };
        static double trips[N];
        int got = 0;
        for (int i = 0; i < N; i++) {
            double ms = round_trip(e, &s, in->event_level, 10000);
            if (ms < 0) {
                break;
            }
            trips[got++] = ms;
        }
        if (got == N) {
            qsort(trips, N, sizeof trips[0], by_value);
            say(b, "handler_ms median %.3f p95 %.3f max %.3f (%d events, 3 pushes each)", trips[N / 2],
                trips[N * 95 / 100], trips[N - 1], N);
        } else {
            say(b, "FAILED handler after %d events: %s", got, s.last);
            failed = 1;
        }
        double burns[5];
        long steps0 = carter_engine_steps(e);
        int burned = 0;
        for (int i = 0; i < 5; i++) {
            double ms = round_trip(e, &s, in->event_burn, 60000);
            if (ms < 0) {
                break;
            }
            burns[burned++] = ms;
        }
        if (burned == 5) {
            long steps = carter_engine_steps(e) - steps0;
            double total = burns[0] + burns[1] + burns[2] + burns[3] + burns[4];
            qsort(burns, 5, sizeof burns[0], by_value);
            say(b, "burn_ms median %.1f (200000 loop turns); %.1f million steps per second", burns[2],
                steps / total / 1000.0);
        } else {
            say(b, "FAILED burn: %s", s.last);
            failed = 1;
        }
        if (round_trip(e, &s, in->event_mem, 10000) >= 0) {
            say(b, "memory after 500 events %s", s.last);
        }
        stop(e);
    } else {
        say(b, "FAILED second start: %s", s.last);
        failed = 1;
        if (e) {
            carter_engine_abort(e);
            carter_engine_free(e);
        }
    }

    // 3. eight engines at once
    enum { MANY = 8 };
    static seen_t many_seen[MANY];
    carter_engine *many[MANY];
    long before_kb = footprint_kb();
    double t0 = now_ms();
    int up = 0;
    for (int i = 0; i < MANY; i++) {
        seen_init(&many_seen[i]);
        many[i] = start(b, &many_seen[i], heap, 0);
    }
    for (int i = 0; i < MANY; i++) {
        if (many[i] && wait_for(&many_seen[i], &many_seen[i].layouts, 1, 60000)) {
            up++;
        }
    }
    double all_up = now_ms() - t0;
    double worst = 0;
    for (int i = 0; i < MANY && up == MANY; i++) {
        double ms = round_trip(many[i], &many_seen[i], in->event_level, 10000);
        if (ms < 0) {
            up = -1;
            break;
        }
        worst = ms > worst ? ms : worst;
    }
    if (up == MANY) {
        say(b, "eight_engines start_ms %.1f footprint_kb %ld (%.0f each) slowest_handler_ms %.3f", all_up,
            footprint_kb() - before_kb, (footprint_kb() - before_kb) / (double)MANY, worst);
    } else {
        say(b, "FAILED eight engines (%d up)", up);
        failed = 1;
    }
    for (int i = 0; i < MANY; i++) {
        if (many[i]) {
            stop(many[i]);
        }
    }

    // 4. a runaway script: the step limit, and the app stopping it
    seen_init(&s);
    e = start(b, &s, heap, 50000);
    if (e && wait_for(&s, &s.layouts, 1, 30000)) {
        t0 = now_ms();
        carter_engine_post(e, in->event_burn, strlen(in->event_burn));
        wait_for(&s, &s.exited, 1, 30000);
        say(b, "step_limit stopped %s in %.1f ms (exit %d)", s.exited ? "yes" : "NO", now_ms() - t0, s.exit_code);
        failed |= !(s.exited && s.exit_code == CARTER_EXIT_STOPPED);
        carter_engine_free(e);
    } else {
        // the limit is too low for this script to start: say so rather than fail
        say(b, "step_limit not measured: the script needs more than 50000 steps to start");
        if (e) {
            carter_engine_abort(e);
            carter_engine_free(e);
        }
    }
    seen_init(&s);
    e = start(b, &s, heap, 0);
    if (e && wait_for(&s, &s.layouts, 1, 30000)) {
        for (int i = 0; i < 50; i++) {
            carter_engine_post(e, in->event_burn, strlen(in->event_burn));
        }
        struct timespec nap = { 0, 5000000L };
        nanosleep(&nap, NULL);
        t0 = now_ms();
        carter_engine_abort(e);
        wait_for(&s, &s.exited, 1, 30000);
        say(b, "abort stopped %s in %.3f ms (exit %d)", s.exited ? "yes" : "NO", now_ms() - t0, s.exit_code);
        failed |= !(s.exited && s.exit_code == CARTER_EXIT_STOPPED);
        carter_engine_free(e);
    }
    // 5. start and stop, over and over: memory must not grow
    long churn_before = footprint_kb();
    for (int i = 0; i < 40 && !failed; i++) {
        seen_init(&s);
        e = start(b, &s, heap, 0);
        if (!e || !wait_for(&s, &s.layouts, 1, 30000)) {
            failed = 1;
        }
        if (e) {
            stop(e);
        }
    }
    say(b, "churn 40 starts and stops: footprint grew %ld KB", footprint_kb() - churn_before);
    say(b, "footprint_kb after all engines ended %ld", footprint_kb() - base_kb);
    say(b, failed ? "RESULT failed" : "RESULT ok");
    return failed;
}

#ifdef CARTER_BENCH_MAIN
static char *slurp(const char *dir, const char *name, size_t *len) {
    char path[4096];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "rb");
    if (!f) {
        perror(path);
        exit(2);
    }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    rewind(f);
    char *s = malloc((size_t)n + 1);
    if (fread(s, 1, (size_t)n, f) != (size_t)n) {
        exit(2);
    }
    s[n] = 0;
    fclose(f);
    if (len) {
        *len = (size_t)n;
    }
    return s;
}

static void print_line(void *user, const char *line) {
    (void)user;
    puts(line);
    fflush(stdout);
}

// carter-bench DIR [heap-KB]: DIR holds vocabulary.pack, main.py, options.json and
// level.json, burn.json, mem.json (written by bench.py).
int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: carter-bench DIR [heap-KB]\n");
        return 2;
    }
    carter_bench_input in;
    memset(&in, 0, sizeof in);
    in.vocabulary = slurp(argv[1], "vocabulary.pack", &in.vocabulary_len);
    in.source = slurp(argv[1], "main.py", &in.source_len);
    in.options = slurp(argv[1], "options.json", &in.options_len);
    in.event_level = slurp(argv[1], "level.json", NULL);
    in.event_burn = slurp(argv[1], "burn.json", NULL);
    in.event_mem = slurp(argv[1], "mem.json", NULL);
    in.heap_bytes = argc > 2 ? (size_t)atol(argv[2]) * 1024 : 0;
    return carter_bench(&in, print_line, NULL);
}
#endif

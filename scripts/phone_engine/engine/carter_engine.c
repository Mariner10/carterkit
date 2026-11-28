// The CAR-TER script engine. See carter_engine.h.
//
// One engine = one MicroPython interpreter with its own state and heap, on its own
// thread. The frozen module `_engine` (carterkit/_phone/_engine.py) runs the script; it
// reaches the host through the `_carterhost` module defined here.
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>

#include "py/builtin.h"
#include "py/compile.h"
#include "py/cstack.h"
#include "py/gc.h"
#include "py/lexer.h"
#include "py/mperrno.h"
#include "py/mphal.h"
#include "py/mpstate.h"
#include "py/nlr.h"
#include "py/objstr.h"
#include "py/runtime.h"
#include "py/stackctrl.h"
#include "shared/runtime/gchelper.h"

#include "carter_engine.h"

typedef struct inbox_item {
    struct inbox_item *next;
    size_t len;
    char data[];
} inbox_item;

struct carter_engine {
    mp_state_ctx_t ctx;
    carter_engine_config config;
    pthread_t thread;
    char *heap;
    size_t stack_bytes;
    // steps
    long steps;                 // all steps so far
    long turn;                  // steps since the script last waited
    volatile int stop;          // set by carter_engine_abort
    int exit_code;
    const char *exit_reason;
    // messages for the script
    pthread_mutex_t lock;
    pthread_cond_t wake;
    inbox_item *first, *last;
    // what the script is printing, up to the end of the line
    char *line;
    size_t line_len, line_cap;
};

static __thread carter_engine *tls_engine;

struct _mp_state_ctx_t *carter_ctx(void) {
    return &tls_engine->ctx;
}

// ─── time, randomness ───────────────────────────────────────────────────────

static uint64_t monotonic_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

mp_uint_t mp_hal_ticks_ms(void) { return (mp_uint_t)(monotonic_ns() / 1000000ull); }
mp_uint_t mp_hal_ticks_us(void) { return (mp_uint_t)(monotonic_ns() / 1000ull); }
mp_uint_t mp_hal_ticks_cpu(void) { return (mp_uint_t)monotonic_ns(); }

uint64_t mp_hal_time_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

// A script that sleeps still stops when the app stops it.
void mp_hal_delay_us(mp_uint_t us) {
    uint64_t end = monotonic_ns() + (uint64_t)us * 1000ull;
    carter_engine *e = tls_engine;
    for (;;) {
        if (e->stop) {
            mp_sched_vm_abort();
            return;
        }
        uint64_t now = monotonic_ns();
        if (now >= end) {
            return;
        }
        uint64_t left = end - now;
        if (left > 20000000ull) {
            left = 20000000ull;
        }
        struct timespec ts = { (time_t)(left / 1000000000ull), (long)(left % 1000000000ull) };
        nanosleep(&ts, NULL);
    }
}
void mp_hal_delay_ms(mp_uint_t ms) { mp_hal_delay_us(ms * 1000); }

unsigned int carter_seed(void) {
    unsigned int seed = 0;
    #if defined(__APPLE__)
    arc4random_buf(&seed, sizeof seed);
    #else
    if (getentropy(&seed, sizeof seed) != 0) {
        seed = (unsigned int)monotonic_ns() ^ (unsigned int)(uintptr_t)tls_engine;
    }
    #endif
    return seed;
}

// ─── steps ──────────────────────────────────────────────────────────────────

void carter_vm_tick(void) {
    carter_engine *e = tls_engine;
    e->steps++;
    if (e->stop) {
        mp_sched_vm_abort();
    } else if (e->config.turn_steps > 0 && ++e->turn > e->config.turn_steps) {
        e->exit_reason = "the script ran too long without waiting";
        e->stop = 1;
        mp_sched_vm_abort();
    }
}

// ─── what the script prints ─────────────────────────────────────────────────

static void emit(carter_engine *e, int kind, const char *bytes, size_t len) {
    if (e->config.out) {
        e->config.out(e->config.user, kind, bytes, len);
    }
}

void mp_hal_stdout_tx_strn_cooked(const char *str, size_t len) {
    carter_engine *e = tls_engine;
    for (size_t i = 0; i < len; i++) {
        char c = str[i];
        if (c == '\r') {
            continue;
        }
        if (c == '\n' || e->line_len >= 64 * 1024) {
            emit(e, CARTER_OUT_PRINT, e->line ? e->line : "", e->line_len);
            e->line_len = 0;
            if (c == '\n') {
                continue;
            }
        }
        if (e->line_len == e->line_cap) {
            size_t cap = e->line_cap ? e->line_cap * 2 : 256;
            char *grown = realloc(e->line, cap);
            if (!grown) {
                continue;
            }
            e->line = grown;
            e->line_cap = cap;
        }
        e->line[e->line_len++] = c;
    }
}

mp_uint_t mp_hal_stdout_tx_strn(const char *str, size_t len) {
    mp_hal_stdout_tx_strn_cooked(str, len);
    return len;
}

// sys.stdin exists and has nothing to read: nobody types into a script.
int mp_hal_stdin_rx_chr(void) {
    mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("a script has no input"));
}

uintptr_t mp_hal_stdio_poll(uintptr_t poll_flags) {
    (void)poll_flags;
    return 0;
}

static void flush_line(carter_engine *e) {
    if (e->line_len) {
        emit(e, CARTER_OUT_PRINT, e->line, e->line_len);
        e->line_len = 0;
    }
}

// ─── imports: built-in modules, and the files the host handed over ─────────

static const carter_file *find_file(const carter_engine *e, const char *path) {
    while (path[0] == '.' && path[1] == '/') {
        path += 2;
    }
    if (path[0] == '/') {
        path++;
    }
    for (size_t i = 0; i < e->config.n_files; i++) {
        if (strcmp(e->config.files[i].path, path) == 0) {
            return &e->config.files[i];
        }
    }
    return NULL;
}

mp_import_stat_t mp_import_stat(const char *path) {
    carter_engine *e = tls_engine;
    if (find_file(e, path)) {
        return MP_IMPORT_STAT_FILE;
    }
    while (path[0] == '.' && path[1] == '/') {
        path += 2;
    }
    if (path[0] == '/') {
        path++;
    }
    size_t n = strlen(path);
    if (n == 0) {
        return MP_IMPORT_STAT_NO_EXIST;
    }
    for (size_t i = 0; i < e->config.n_files; i++) {
        const char *p = e->config.files[i].path;
        if (strncmp(p, path, n) == 0 && p[n] == '/') {
            return MP_IMPORT_STAT_DIR;
        }
    }
    return MP_IMPORT_STAT_NO_EXIST;
}

mp_lexer_t *mp_lexer_new_from_file(qstr filename) {
    const carter_file *f = find_file(tls_engine, qstr_str(filename));
    if (!f) {
        mp_raise_OSError(MP_ENOENT);
    }
    return mp_lexer_new_from_str_len(filename, f->data, f->len, 0);
}

// `open` is a name, with nothing behind it: a script keeps its data with hub.store.
static mp_obj_t no_open(size_t n, const mp_obj_t *args, mp_map_t *kw) {
    (void)n; (void)args; (void)kw;
    mp_raise_msg(&mp_type_OSError, MP_ERROR_TEXT("a script has no files; use hub.store"));
}
MP_DEFINE_CONST_FUN_OBJ_KW(mp_builtin_open_obj, 1, no_open);

// ─── the _carterhost module ─────────────────────────────────────────────────

// send(text): one message to the host.
static mp_obj_t host_send(mp_obj_t text) {
    size_t len;
    const char *bytes = mp_obj_str_get_data(text, &len);
    emit(tls_engine, CARTER_OUT_MESSAGE, bytes, len);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_send_obj, host_send);

// recv(ms): the next message from the host, or None after `ms` milliseconds
// (negative: wait until one comes).
static mp_obj_t host_recv(mp_obj_t ms_in) {
    carter_engine *e = tls_engine;
    mp_int_t ms = mp_obj_get_int(ms_in);
    e->turn = 0;                                   // the script waited
    inbox_item *item = NULL;
    pthread_mutex_lock(&e->lock);
    if (!e->first && !e->stop && ms != 0) {
        if (ms < 0) {
            while (!e->first && !e->stop) {
                pthread_cond_wait(&e->wake, &e->lock);
            }
        } else {
            struct timespec until;
            clock_gettime(CLOCK_REALTIME, &until);
            until.tv_sec += ms / 1000;
            until.tv_nsec += (long)(ms % 1000) * 1000000L;
            if (until.tv_nsec >= 1000000000L) {
                until.tv_sec++;
                until.tv_nsec -= 1000000000L;
            }
            while (!e->first && !e->stop) {
                if (pthread_cond_timedwait(&e->wake, &e->lock, &until) == ETIMEDOUT) {
                    break;
                }
            }
        }
    }
    if (e->first) {
        item = e->first;
        e->first = item->next;
        if (!e->first) {
            e->last = NULL;
        }
    }
    int stop = e->stop;
    pthread_mutex_unlock(&e->lock);
    if (stop) {
        free(item);
        mp_sched_vm_abort();
        mp_handle_pending(true);
        return mp_const_none;
    }
    if (!item) {
        return mp_const_none;
    }
    // Copy into the script's memory before anything can raise, then release ours.
    nlr_buf_t nlr;
    if (nlr_push(&nlr) == 0) {
        mp_obj_t text = mp_obj_new_str(item->data, item->len);
        nlr_pop();
        free(item);
        return text;
    }
    free(item);
    nlr_jump(nlr.ret_val);
}
static MP_DEFINE_CONST_FUN_OBJ_1(host_recv_obj, host_recv);

static mp_obj_t text_or_none(const char *bytes, size_t len) {
    return bytes ? mp_obj_new_str(bytes, len) : mp_const_none;
}
// vocabulary(start, length): that slice of the packed control vocabulary, as text. The
// pack stays in the host's memory; a script reads only the parts it uses.
static mp_obj_t host_vocabulary(mp_obj_t start_in, mp_obj_t length_in) {
    const carter_engine_config *c = &tls_engine->config;
    mp_int_t start = mp_obj_get_int(start_in), length = mp_obj_get_int(length_in);
    if (!c->vocabulary || start < 0 || length < 0 || (size_t)start > c->vocabulary_len
        || (size_t)length > c->vocabulary_len - (size_t)start) {
        mp_raise_ValueError(MP_ERROR_TEXT("no such part of the vocabulary"));
    }
    return mp_obj_new_str(c->vocabulary + start, (size_t)length);
}
static MP_DEFINE_CONST_FUN_OBJ_2(host_vocabulary_obj, host_vocabulary);

// has_vocabulary(): did the host hand one over?
static mp_obj_t host_has_vocabulary(void) {
    return mp_obj_new_bool(tls_engine->config.vocabulary != NULL);
}
static MP_DEFINE_CONST_FUN_OBJ_0(host_has_vocabulary_obj, host_has_vocabulary);
static mp_obj_t host_source(void) {
    return text_or_none(tls_engine->config.source, tls_engine->config.source_len);
}
static MP_DEFINE_CONST_FUN_OBJ_0(host_source_obj, host_source);
static mp_obj_t host_options(void) {
    return text_or_none(tls_engine->config.options, tls_engine->config.options_len);
}
static MP_DEFINE_CONST_FUN_OBJ_0(host_options_obj, host_options);

// steps(): steps run so far (for measurements).
static mp_obj_t host_steps(void) {
    return mp_obj_new_int_from_ll(tls_engine->steps);
}
static MP_DEFINE_CONST_FUN_OBJ_0(host_steps_obj, host_steps);

static const mp_rom_map_elem_t carterhost_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR__carterhost) },
    { MP_ROM_QSTR(MP_QSTR_send), MP_ROM_PTR(&host_send_obj) },
    { MP_ROM_QSTR(MP_QSTR_recv), MP_ROM_PTR(&host_recv_obj) },
    { MP_ROM_QSTR(MP_QSTR_vocabulary), MP_ROM_PTR(&host_vocabulary_obj) },
    { MP_ROM_QSTR(MP_QSTR_has_vocabulary), MP_ROM_PTR(&host_has_vocabulary_obj) },
    { MP_ROM_QSTR(MP_QSTR_source), MP_ROM_PTR(&host_source_obj) },
    { MP_ROM_QSTR(MP_QSTR_options), MP_ROM_PTR(&host_options_obj) },
    { MP_ROM_QSTR(MP_QSTR_steps), MP_ROM_PTR(&host_steps_obj) },
};
static MP_DEFINE_CONST_DICT(carterhost_globals, carterhost_globals_table);

const mp_obj_module_t carterhost_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&carterhost_globals,
};
MP_REGISTER_MODULE(MP_QSTR__carterhost, carterhost_module);

// ─── required by the interpreter ───────────────────────────────────────────

void gc_collect(void) {
    gc_collect_start();
    gc_helper_collect_regs_and_stack();
    gc_collect_end();
}

void nlr_jump_fail(void *val) {
    (void)val;
    fprintf(stderr, "carter engine: uncaught error outside the script\n");
    abort();
}

#ifndef NDEBUG
void __assert_func(const char *file, int line, const char *func, const char *expr) {
    fprintf(stderr, "carter engine: assertion %s failed at %s:%d (%s)\n", expr, file, line, func);
    abort();
}
#endif

// ─── one engine's life ──────────────────────────────────────────────────────

// Errors while starting, as a message the host shows like any other script error.
static void emit_error(carter_engine *e, const char *where, mp_obj_t exc) {
    vstr_t text;
    vstr_init(&text, 256);
    mp_print_t print = { &text, (mp_print_strn_t)vstr_add_strn };
    mp_obj_print_exception(&print, exc);
    vstr_t msg;
    vstr_init(&msg, text.len + 64);
    vstr_printf(&msg, "{\"t\":\"error\",\"where\":\"%s\",\"text\":\"", where);
    for (size_t i = 0; i < text.len; i++) {
        unsigned char c = (unsigned char)text.buf[i];
        if (c == '"' || c == '\\') {
            vstr_add_byte(&msg, '\\');
            vstr_add_byte(&msg, c);
        } else if (c == '\n') {
            vstr_add_str(&msg, "\\n");
        } else if (c < 0x20) {
            vstr_printf(&msg, "\\u%04x", c);
        } else {
            vstr_add_byte(&msg, c);
        }
    }
    vstr_add_str(&msg, "\"}");
    emit(e, CARTER_OUT_MESSAGE, msg.buf, msg.len);
    vstr_clear(&msg);
    vstr_clear(&text);
}

static void __attribute__((noinline)) engine_run(carter_engine *e) {
    volatile int stack_top = 0;
    mp_stack_set_top((void *)&stack_top);
    mp_cstack_init_with_top((void *)&stack_top, e->stack_bytes - e->stack_bytes / 4);
    gc_init(e->heap, e->heap + e->config.heap_bytes);
    mp_init();
    if (e->config.files_first == 0) {
        // built-in modules first, then the script's own files
        mp_obj_list_t *path = MP_OBJ_TO_PTR(mp_sys_path);
        if (path->len >= 2) {
            mp_obj_t first = path->items[0];
            path->items[0] = path->items[1];
            path->items[1] = first;
        }
    }
    nlr_buf_t nlr;
    nlr_set_abort(&nlr);
    if (nlr_push(&nlr) == 0) {
        mp_obj_t module = mp_import_name(MP_QSTR__engine, mp_const_none, MP_OBJ_NEW_SMALL_INT(0));
        mp_obj_t code = mp_call_function_0(mp_load_attr(module, MP_QSTR_main));
        e->exit_code = mp_obj_is_small_int(code) ? (int)MP_OBJ_SMALL_INT_VALUE(code) : CARTER_EXIT_OK;
        nlr_pop();
    } else if (nlr.ret_val == NULL) {
        e->exit_code = CARTER_EXIT_STOPPED;        // nothing in the script can catch this
        if (!e->exit_reason) {
            e->exit_reason = "stopped";
        }
    } else {
        e->exit_code = CARTER_EXIT_ENGINE;
        nlr_buf_t again;
        if (nlr_push(&again) == 0) {
            emit_error(e, "engine", MP_OBJ_FROM_PTR(nlr.ret_val));
            nlr_pop();
        }
    }
    nlr_set_abort(NULL);
    flush_line(e);
    mp_deinit();
}

static void __attribute__((noinline)) engine_bind(carter_engine *e) {
    tls_engine = e;
}

static void *engine_thread(void *arg) {
    carter_engine *e = arg;
    engine_bind(e);
    engine_run(e);
    const char *reason = e->exit_reason ? e->exit_reason : "";
    if (e->config.out) {
        e->config.out(e->config.user, CARTER_OUT_EXIT, reason, (size_t)e->exit_code);
    }
    return NULL;
}

carter_engine *carter_engine_start(const carter_engine_config *config) {
    carter_engine *e = calloc(1, sizeof *e);
    if (!e) {
        return NULL;
    }
    e->config = *config;
    if (e->config.heap_bytes == 0) {
        e->config.heap_bytes = 4u * 1024 * 1024;
    }
    e->stack_bytes = config->stack_bytes ? config->stack_bytes : 1024u * 1024;
    if (e->config.turn_steps == 0) {
        e->config.turn_steps = CARTER_TURN_STEPS;
    }
    e->heap = malloc(e->config.heap_bytes);
    if (!e->heap) {
        free(e);
        return NULL;
    }
    pthread_mutex_init(&e->lock, NULL);
    pthread_cond_init(&e->wake, NULL);
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, e->stack_bytes);
    int failed = pthread_create(&e->thread, &attr, engine_thread, e);
    pthread_attr_destroy(&attr);
    if (failed) {
        free(e->heap);
        free(e);
        return NULL;
    }
    return e;
}

int carter_engine_post(carter_engine *e, const char *json, size_t len) {
    inbox_item *item = malloc(sizeof *item + len);
    if (!item) {
        return -1;
    }
    item->next = NULL;
    item->len = len;
    memcpy(item->data, json, len);
    pthread_mutex_lock(&e->lock);
    if (e->last) {
        e->last->next = item;
    } else {
        e->first = item;
    }
    e->last = item;
    pthread_cond_signal(&e->wake);
    pthread_mutex_unlock(&e->lock);
    return 0;
}

void carter_engine_abort(carter_engine *e) {
    pthread_mutex_lock(&e->lock);
    e->stop = 1;
    pthread_cond_signal(&e->wake);
    pthread_mutex_unlock(&e->lock);
}

long carter_engine_steps(const carter_engine *e) {
    return e->steps;
}

void carter_engine_free(carter_engine *e) {
    pthread_join(e->thread, NULL);
    while (e->first) {
        inbox_item *next = e->first->next;
        free(e->first);
        e->first = next;
    }
    pthread_mutex_destroy(&e->lock);
    pthread_cond_destroy(&e->wake);
    free(e->line);
    free(e->heap);
    free(e);
}

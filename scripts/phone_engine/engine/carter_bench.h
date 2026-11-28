// Measures the engine (bench.c). Not part of the app: its tests call it on a phone.
#ifndef CARTER_BENCH_H
#define CARTER_BENCH_H
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    size_t heap_bytes;                 // 0: 4 MB
    const char *vocabulary;
    size_t vocabulary_len;
    const char *source;                // tests/phone_engine/bench/main.py
    size_t source_len;
    const char *options;
    size_t options_len;
    const char *event_level;           // the message that uses the `level` slider (NUL-terminated)
    const char *event_burn;
    const char *event_mem;
} carter_bench_input;

typedef void (*carter_bench_report)(void *user, const char *line);

// Runs every measurement, reporting one line each. Returns 0 if all of them worked.
int carter_bench(const carter_bench_input *input, carter_bench_report report, void *user);

#ifdef __cplusplus
}
#endif
#endif

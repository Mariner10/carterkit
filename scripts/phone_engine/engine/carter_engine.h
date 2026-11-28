// The CAR-TER script engine: one script, one interpreter, one thread.
//
// The host (the app, or the stdio bridge used by `carterkit run --phone`) starts an
// engine with a script and its options, hands it messages with carter_engine_post, and
// receives the script's messages through `out`. The messages are the JSON objects of
// carterkit/script.py. The engine has no files and no network of its own: everything
// outside goes through those messages.
#ifndef CARTER_ENGINE_H
#define CARTER_ENGINE_H
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct carter_engine carter_engine;

// A script that runs this many steps without waiting (`await`) is stopped: it would
// otherwise hold a processor core for good. About 1.3 seconds of pure computation on an
// iPhone 11 Pro (15 million steps a second); a handler normally takes a few thousand steps.
#define CARTER_TURN_STEPS 20000000L

// One Python file the script may import (its own modules), by path: "util.py",
// "parts/__init__.py".
typedef struct {
    const char *path;
    const char *data;
    size_t len;
} carter_file;

enum {
    CARTER_OUT_MESSAGE = 0,   // one JSON message from the script
    CARTER_OUT_PRINT = 1,     // one line the script printed
    CARTER_OUT_EXIT = 2,      // the engine has ended; `len` is the exit code, `bytes` a reason or ""
};

// Exit codes.
enum {
    CARTER_EXIT_OK = 0,
    CARTER_EXIT_FAILED = 1,        // the script raised
    CARTER_EXIT_NOT_LOADED = 2,    // the script could not be loaded
    CARTER_EXIT_STOPPED = 3,       // carter_engine_abort, or it ran too long without waiting
    CARTER_EXIT_ENGINE = 4,        // the engine itself failed (out of memory while starting)
};

// Called on the engine's thread. `bytes` is valid only during the call.
typedef void (*carter_engine_out)(void *user, int kind, const char *bytes, size_t len);

typedef struct {
    size_t heap_bytes;            // the script's whole memory; 0: 4 MB
    size_t stack_bytes;           // the engine thread's stack; 0: 1 MB
    long turn_steps;              // most steps between two waits; 0: CARTER_TURN_STEPS; negative: no limit
    const carter_file *files;     // the script's own modules
    size_t n_files;
    int files_first;              // look in `files` before the built-in modules (tests only)
    const char *vocabulary;       // the packed control vocabulary (carterkit's compile_vocabulary), or NULL
    size_t vocabulary_len;
    const char *source;           // the script
    size_t source_len;
    const char *options;          // JSON: {"layout":..., "fetch_hosts":[...], "name":"main.py"}
    size_t options_len;
    carter_engine_out out;
    void *user;
} carter_engine_config;

// Everything the config points at must stay valid until carter_engine_free returns.
// Returns NULL if the thread or the memory could not be had.
carter_engine *carter_engine_start(const carter_engine_config *config);

// Hand the script one JSON message. Safe from any thread. Returns 0 once queued.
int carter_engine_post(carter_engine *engine, const char *json, size_t len);

// Stop the script now, whatever it is doing. Safe from any thread.
void carter_engine_abort(carter_engine *engine);

// Steps the script has run so far (backward jumps and returns). Safe from any thread.
long carter_engine_steps(const carter_engine *engine);

// Wait for the engine to end and release it. Call carter_engine_abort first, or post
// {"t":"stop"}, or this waits for the script.
void carter_engine_free(carter_engine *engine);

#ifdef __cplusplus
}
#endif
#endif

// The CAR-TER script engine: MicroPython, configured to hold exactly what
// carterkit._core.ENGINE_MODULES lists. No files, no sockets, no threads, no processes,
// no native code. The same configuration builds the Linux test engine and the engine
// inside the app, so there are no -D flags: everything is in this file.
#include <port/mpconfigport_common.h>

#define MICROPY_CONFIG_ROM_LEVEL            (MICROPY_CONFIG_ROM_LEVEL_EXTRA_FEATURES)

// One interpreter per layout, each on its own thread: the whole interpreter state sits
// behind a per-thread pointer (carter_engine.c).
struct _mp_state_ctx_t;
struct _mp_state_ctx_t *carter_ctx(void) __attribute__((const));
#define mp_state_ctx                        (*carter_ctx())

// Turns on engine.patch: dicts keep insertion order, as Python 3.7+ guarantees and
// carterkit relies on; nothing takes the address of the interpreter state at build time.
#define CARTER_ENGINE                       (1)
// The same big-integer digits on every machine, so the built-in bytecode is the same.
#define MPZ_DIG_SIZE                        (16)
#define MICROPY_KBD_EXCEPTION               (0)

#define MICROPY_ENABLE_COMPILER             (1)
#define MICROPY_ENABLE_GC                   (1)
#define MICROPY_ENABLE_SCHEDULER            (1)
#define MICROPY_ENABLE_VM_ABORT             (1)
#define MICROPY_STACK_CHECK                 (1)
#define MICROPY_FLOAT_IMPL                  (MICROPY_FLOAT_IMPL_DOUBLE)
#define MICROPY_LONGINT_IMPL                (MICROPY_LONGINT_IMPL_MPZ)
#define MICROPY_ERROR_REPORTING             (MICROPY_ERROR_REPORTING_DETAILED)
#define MICROPY_ENABLE_SOURCE_LINE          (1)
#define MICROPY_ENABLE_EMERGENCY_EXCEPTION_BUF (1)
#define MICROPY_EMERGENCY_EXCEPTION_BUF_SIZE (256)
#define MICROPY_MALLOC_USES_ALLOCATED_SIZE  (1)
#define MICROPY_MEM_STATS                   (1)
#define MICROPY_OPT_COMPUTED_GOTO           (1)
#define MICROPY_PY_GC_COLLECT_RETVAL        (1)
#define MICROPY_GCREGS_SETJMP               (1)

// carterkit and its stand-ins are built in as bytecode (frozen_content.c).
#ifndef MICROPY_MODULE_FROZEN_MPY
#define MICROPY_MODULE_FROZEN_MPY           (1)
#endif
#ifndef MICROPY_QSTR_EXTRA_POOL
#define MICROPY_QSTR_EXTRA_POOL             mp_qstr_frozen_const_pool
#endif
#define MICROPY_PERSISTENT_CODE_LOAD        (0)

// Not in the engine.
#define MICROPY_PY_OS                       (0)
#define MICROPY_PY_SELECT                   (0)
#define MICROPY_PY_UCTYPES                  (0)
#define MICROPY_PY_DEFLATE                  (0)
#define MICROPY_PY_FRAMEBUF                 (0)
#define MICROPY_PY_PLATFORM                 (0)
#define MICROPY_PY_MACHINE                  (0)
#define MICROPY_PY_THREAD                   (0)
#define MICROPY_PY_RE                       (0)   // replaced by carterkit/_phone/re.py
#define MICROPY_PY_SYS_ARGV                 (0)
#define MICROPY_PY_SYS_EXIT                 (1)
#define MICROPY_PY_BUILTINS_INPUT           (0)
#define MICROPY_PY_BUILTINS_HELP            (0)
#define MICROPY_PY_MICROPYTHON_MEM_INFO     (1)
#define MICROPY_EMIT_X64                    (0)
#define MICROPY_EMIT_ARM                    (0)
#define MICROPY_EMIT_THUMB                  (0)
#define MICROPY_EMIT_INLINE_THUMB           (0)

// In the engine.
#define MICROPY_PY_ASYNCIO                  (1)
#define MICROPY_PY_JSON                     (1)
#define MICROPY_PY_HASHLIB                  (1)
#define MICROPY_PY_HASHLIB_SHA256           (1)
#define MICROPY_PY_BINASCII                 (1)
#define MICROPY_PY_BINASCII_CRC32           (0)
#define MICROPY_PY_HEAPQ                    (1)
#define MICROPY_PY_RANDOM                   (1)
#define MICROPY_PY_RANDOM_EXTRA_FUNCS       (1)
#define MICROPY_PY_TIME                     (1)
#define MICROPY_PY_TIME_TIME_TIME_NS        (1)
#define MICROPY_PY_TIME_GMTIME_LOCALTIME_MKTIME (0)
#define MICROPY_PY_TIME_INCLUDEFILE         "carter_time.h"
#define MICROPY_PY_ERRNO                    (1)
#define MICROPY_PY_IO                       (1)
#define MICROPY_PY_SYS                      (1)
#define MICROPY_PY_SYS_PATH                 (1)
#define MICROPY_PY_SYS_STDFILES             (1)   // sys.stdout is what print writes to; sys.stdin has nothing
#define MICROPY_PY_SYS_STDIO_BUFFER         (0)
#define MICROPY_PY_SYS_PLATFORM             "carter"

extern unsigned int carter_seed(void);
#define MICROPY_PY_RANDOM_SEED_INIT_FUNC    (carter_seed())

// Called by the interpreter on every backward jump and every return: counts steps and
// stops a script that runs too long without waiting, or that the app has stopped.
extern void carter_vm_tick(void);
#define MICROPY_VM_HOOK_LOOP                carter_vm_tick();
#define MICROPY_VM_HOOK_RETURN              carter_vm_tick();

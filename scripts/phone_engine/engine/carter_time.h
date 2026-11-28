// time.time() for the engine (included by MicroPython's extmod/modtime.c).
static mp_obj_t mp_time_time_get(void) {
    return mp_obj_new_float((mp_float_t)mp_hal_time_ns() / 1e9);
}

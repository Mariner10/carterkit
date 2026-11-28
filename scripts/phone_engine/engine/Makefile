# Generates the engine's C sources (the package the app and the Linux test engine both
# compile). Run through ../build-engine.sh, which sets MICROPYTHON_TOP, PACKAGE_DIR and
# CARTERKIT_SRC.
ENGINE_DIR := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
BUILD ?= build
include $(MICROPYTHON_TOP)/py/mkenv.mk
include $(TOP)/py/py.mk

EMBED_PORT = $(TOP)/ports/embed

# MicroPython's own modules that the engine contains, beyond py/.
EXTMOD = modasyncio.c modbinascii.c modhashlib.c modheapq.c modjson.c modrandom.c modtime.c
SRC_QSTR += $(addprefix extmod/,$(EXTMOD)) shared/runtime/sys_stdio_mphal.c carter_engine.c

MICROPY_ROM_TEXT_COMPRESSION ?= 0
FROZEN_MANIFEST = $(ENGINE_DIR)../manifest.py
MPY_LIB_DIR = $(ENGINE_DIR)..

CFLAGS += -I$(ENGINE_DIR) -I$(TOP) -I$(BUILD) -I$(EMBED_PORT) -Wall -std=gnu99
vpath %.c $(ENGINE_DIR)

GENHDR_OUTPUT = $(addprefix $(BUILD)/genhdr/, moduledefs.h mpversion.h qstrdefs.generated.h root_pointers.h)

.PHONY: all
all: $(GENHDR_OUTPUT) $(BUILD)/frozen_content.c
	$(Q)$(RM) -rf $(PACKAGE_DIR)
	$(Q)$(MKDIR) -p $(addprefix $(PACKAGE_DIR)/,py extmod shared/runtime genhdr port lib/crypto-algorithms include)
	$(Q)$(CP) $(TOP)/py/*.[ch] $(PACKAGE_DIR)/py
	$(Q)$(CP) $(addprefix $(TOP)/extmod/,$(EXTMOD)) $(TOP)/extmod/modtime.h $(TOP)/extmod/modplatform.h $(TOP)/extmod/misc.h $(PACKAGE_DIR)/extmod
	$(Q)$(CP) $(TOP)/shared/runtime/gchelper.h $(TOP)/shared/runtime/gchelper_generic.c $(TOP)/shared/runtime/sys_stdio_mphal.c $(PACKAGE_DIR)/shared/runtime
	$(Q)$(CP) $(TOP)/lib/crypto-algorithms/sha256.[ch] $(PACKAGE_DIR)/lib/crypto-algorithms
	$(Q)$(CP) $(GENHDR_OUTPUT) $(PACKAGE_DIR)/genhdr
	$(Q)$(CP) $(EMBED_PORT)/port/mpconfigport_common.h $(EMBED_PORT)/port/mphalport.h $(PACKAGE_DIR)/port
	$(Q)$(CP) $(BUILD)/frozen_content.c $(PACKAGE_DIR)/frozen_content.c
	$(Q)$(CP) $(ENGINE_DIR)mpconfigport.h $(ENGINE_DIR)carter_time.h $(ENGINE_DIR)carter_engine.c $(PACKAGE_DIR)
	$(Q)$(CP) $(ENGINE_DIR)carter_engine.h $(PACKAGE_DIR)/include
	$(Q)$(CP) $(TOP)/LICENSE $(PACKAGE_DIR)/LICENSE-MicroPython

include $(TOP)/py/mkrules.mk

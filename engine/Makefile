SRC := build/snes
CXX ?= g++
PGO ?=
FLAGS := -O3 $(PGO) -march=native -fPIC -w -fno-strict-aliasing -std=gnu++17 \
  -DLAGFIX -D__LIBRETRO__ -DHAVE_STRINGS_H -DHAVE_STDINT_H -DRIGHTSHIFT_IS_SAR \
  -DGIT_VERSION=\"sm\" \
  -I$(SRC)/libretro -I$(SRC) -I$(SRC)/apu -I$(SRC)/apu/bapu
NAMES := apu/apu apu/bapu/dsp/sdsp apu/bapu/smp/smp apu/bapu/smp/smp_state bsx c4 c4emu cheats cheats2 clip \
  conffile controls cpu cpuexec cpuops crosshairs dma dsp dsp1 dsp2 dsp3 dsp4 fxinst fxemu gfx globals logger \
  memmap obc1 msu1 ppu stream sa1 sa1cpu sdd1 sdd1emu seta seta010 seta011 seta018 snapshot snes9x spc7110 \
  srtc tile libretro/libretro
OBJ := $(NAMES:%=build/obj/%.o) build/obj/shim.o build/obj/search.o

build/libsmcore.so: $(OBJ)
	$(CXX) $(FLAGS) $(LDX) -shared -o $@ $^ -lm -lpthread

build/obj/search.o: policy.h

build/obj/shim.o build/obj/search.o: build/obj/%.o: %.cpp
	@mkdir -p $(@D)
	$(CXX) $(FLAGS) -c $< -o $@

build/obj/%.o: $(SRC)/%.cpp
	@mkdir -p $(@D)
	$(CXX) $(FLAGS) -c $< -o $@

.PHONY: names
names:
	@echo $(NAMES)

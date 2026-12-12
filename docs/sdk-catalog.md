# Cihaz ve SDK kataloğu

`config/devices.json` tek cihaz/SDK listesidir. Bir SDK'ya birden fazla
cihaz bağlanabilir. Cihazın Qt majörü, işlemci mimarisi ve glibc sınırı
masanın başında tahmin edilmez; kullanılan SDK ve bilinen iyi cihaz
çıktısından doğrulanır. Mimari ve glibc sınırı bilinmiyorsa boş bırakılır:
doktor ölçümü gösterir ama uyumlu olduğunu varsaymaz.

```sh
python3 tools/devices.py list
python3 tools/devices.py add-sdk yocto-lab --label "Yocto lab SDK"
python3 tools/devices.py add-device panel-a --sdk yocto-lab --architecture aarch64 --qt 6
export SDK_YOCTO_LAB_TOOLCHAIN=/absolute/path/to/trusted-toolchain.cmake
# Gerekirse: export SDK_YOCTO_LAB_TARGET_ROOT=/absolute/path/to/target/sysroot
cmake --preset panel-a
cmake --build --preset panel-a
```

`add-device` hem `panel-a` hem `panel-a-debug` preset'ini üretir. Kataloğu
elle değiştirirsen `python3 tools/devices.py sync` çalıştır; CI güncel
presets dosyasını denetler. Ayrı bir cihaz aynı aileden farklı bir SDK
kullanıyorsa `SDK_PANEL_A_TOOLCHAIN` / `SDK_PANEL_A_TARGET_ROOT`
değerleri aile varsayılanından önce gelir. Çalışma istasyonuna veya cihaza
özel mutlak yolları repoya koyma; ortam değişkeni veya ignore edilen
`CMakeUserPresets.json` kullan.

## SDK doktoru

```sh
python3 tools/sdk_doctor.py panel-a
python3 tools/sdk_doctor.py panel-a-debug -D DEVICE_QT=6 -D QT_HOST_PATH=/path/to/host-qt
python3 tools/sdk_doctor.py example-armhf --configure-only
```

Varsayılan çalışma geçici bir dizinde configure eder ve örnek
uygulamayı derler; varsa EGL/Qt/SDK link sorunları bu aşamada ortaya çıkar.
ELF makinesi, dinamik yükleyici ve GLIBC/GLIBCXX gereksinimleri raporlanır.
Hedef Qt kütüphanelerinin SDK kökü dışında bulunması configure hatasıdır;
Qt 6 gibi sürümlerin host araçları bu sınırın dışındadır.
`--configure-only` ELF testi yapmaz. Doktor SSH bağlantısı kurmaz, gerçek
cihazı veya cihazdaki transitif bağımlılıkları doğrulamaz.

## Kütüphaneler

Ana uygulamanın kaynakları ve başlıkları `app/` altındadır.
Kendi kütüphanelerinde `lib/<ad>/CMakeLists.txt` tek başına configure/build/test edilebilen
bir kütüphanenin giriş noktasıdır. Ana CMake'e
`add_subdirectory(lib/<ad>)` ekle, uygulamayı isimli CMake hedefine bağla.
Başka bir kütüphanenin başlıklarını elle global include yollarına ekleme.

```sh
cmake -S lib/core -B build/core-standalone -G Ninja
cmake --build build/core-standalone
ctest --test-dir build/core-standalone --output-on-failure
```

Dışarıdan alınan kütüphaneleri [third_party](../lib/third_party/README.md) altında açıkça kaydet.

### Statik veya dinamik kütüphane

Kütüphanenin kodunda `main()` bulunmaz. `app/main.cpp` uygulamanın giriş
noktasıdır; `lib/core/tests/core_test.c` ise yalnızca test için ayrı bir
çalıştırılabilir hedefin giriş noktasıdır. `BUILD_TESTING=OFF` ile bu test
hedefi hiç oluşturulmaz.

Varsayılan **statik**; `BUILD_SHARED_LIBS=ON` tipini ayrıca belirtmeyen
kütüphaneleri dinamik yapar. Var olan bir preset'in derleme dizininde
statik/dinamik arasında gidip gelmek yerine `host-shared` veya ayrı bir
build dizini kullan. Sadece örnek core kütüphanesinin türünü seçmek için
`DEVICE_CORE_LINKAGE=STATIC` veya `SHARED` kullan; `AUTO` genel seçime uyar.
Başka kütüphaneler isterse kendi açık `STATIC` / `SHARED` seçimini tanımlar.

```sh
cmake --preset host-shared
cmake --build --preset host-shared
ctest --preset host-shared

cmake -S lib/core -B build/core-shared -G Ninja -DDEVICE_CORE_LINKAGE=SHARED
cmake --build build/core-shared
ctest --test-dir build/core-shared --output-on-failure
```

Dinamik derlemede uygulamayla birlikte çalışma zamanı kütüphaneleri de
gerekir. `cmake --install` bunları staging ağacına koyar, fakat tek
binary gönderen SSH lab aracı bağımlılıkları cihaza taşımaz. Bu yüzden lab
için statik varsayılanı kullan veya hedefte uyumlu dinamik kütüphanelerin
zaten doğru dizinde bulunduğunu doğrula.

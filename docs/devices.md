# Cihaz SDK'sı, Qt Creator ve çalışma zamanı

## 1. SDK sözleşmesi

Güvendiğin ve ana bilgisayarında çalışabilen vendor toolchain dosyasını kullan.
Bu dosya Linux hedefini, işlemciyi, C ve C++ derleyicilerini tanımlamalı. Sabit
yollar yerine dosyaya göre göreli SDK yolu için kendi toolchain'inde
`CMAKE_CURRENT_LIST_DIR` kullan. Kalıp vendor dosyasını **dahil eder**; derleyici
seçimini, link kütüphanesi sırasını, libc'yi veya sysroot bayraklarını yeniden icat etmez.

Adaptör CMake'in programları host tarafında, başlıkları/kütüphaneleri/paketleri
hedef köklerinde aramasını sağlar. `SDK_<CIHAZ>_TARGET_ROOT` yalnızca CMake'in
arama konumuna eklenir; **`--sysroot` değildir**. Özellikle example-armhf gibi toolchain'in
kendi libc/libstdc++ düzeni ile vendor sysroot'unu ayrı kullanan cihazlarda bu
ayrımı koru. Yeni bir `pkg-config` bağımlılığı eklersen SDK'nın sağladığı hedef
`PKG_CONFIG_LIBDIR` ve gerekiyorsa `PKG_CONFIG_SYSROOT_DIR` değerlerini SDK ortamında
ayarla; makinenin varsayılan paket listesini hedef derleme için kullanma.

Kiti/derleyiciyi değiştirdiğinde aynı CMake önbelleğini kullanma:
`cmake --fresh --preset example-armhf` veya başka bir build dizini seç. Gerçek bir cihaz
derlemesi, başarılı configure'dan ibaret değildir. Hedef ELF'i, yükleyiciyi,
ARM float ABI'yi ve glibc/libstdc++ sürümlerini cihazdaki bilinen iyi bir çıktı ile
karşılaştır. `check-elf.py` için `--interpreter`, `--float-abi` ve
`--max-glibcxx` değerlerini o cihazın doğrulanmış sözleşmesinden al. Script yalnız
verdiğin ELF'in gereksinimlerini denetler; dağıtacağın her bağımlı .so'yu ayrıca incele.
Kontrol için hedef dosyayı host'ta `ldd` ile çalıştırma.

Qt Creator ortam değişkenlerini sürekli girmek yerine, depoya eklenmeyen
`CMakeUserPresets.json` dosyasında bir kişisel preset kullanabilirsin:

```json
{
  "version": 5,
  "configurePresets": [
    {
      "name": "example-armhf-local-qt",
      "inherits": "example-armhf-debug",
      "environment": { "SDK_EXAMPLE_ARMHF_TOOLCHAIN": "/absolute/path/to/toolchain.cmake" },
      "cacheVariables": {
        "DEVICE_QT": "4",
        "QT_QMAKE_EXECUTABLE": "/absolute/path/to/vendor/qmake"
      }
    }
  ],
  "buildPresets": [
    { "name": "example-armhf-local-qt", "configurePreset": "example-armhf-local-qt" }
  ]
}
```

## 2. İsteğe bağlı Qt

- **Qt 4, example-arm-qt4/example-armhf:** `-DDEVICE_QT=4` ve
  `-DQT_QMAKE_EXECUTABLE=/absolute/path/to/vendor/qmake`. `qmake -query` ile
  Qt sürümünü ve hedef başlık/kütüphane dizinlerini doğrula. Qt 4 örneği
  C++98'de kalır.
- **Qt 5, example-arm-qt5/example-aarch64:** `-DDEVICE_QT=5`. SDK'nın hedef `Qt5Config.cmake`
  dosyasını bulunur kıl; gerekirse `-DQt5_DIR=/target/sdk/.../cmake/Qt5`.
  Örnek Qt 5.12+ / C++11 ister; daha eski SDK için destek kararı ve test
  projeye özel yapılmalı.
- **Qt 6, yeni cihaz:** `-DDEVICE_QT=6`, hedef Qt 6 SDK kurulumu ve aynı sürümün
  host Qt araçları (`-DQT_HOST_PATH=/absolute/host/qt`) gerekir. Qt 6 SDK'nın
  kendi CMake toolchain/chainload talimatını izle. Örnek profillere Qt 6
  atanmadı; bu cihazlar için Qt sürümü karışırsa configure durur. Yeni cihaz
  eklerken eşleşen SDK ve ABI sözleşmesini önce tanımla.

## 3. Qt Creator

1. `CMakeLists.txt` dosyasını aç; **Projects → Build** altında uygun configure preset'i
   ve SDK ile aynı host CMake/Ninja araç setini seç. Qt 4 cihazları için kitte
   qmake'i vendor yoluyla tanımla. Bir SDK'yı hem kit bayraklarıyla hem de
   farklı bir toolchain dosyasıyla iki defa tanımlama.
2. İlk derlemede CMake çıktısından derleyici yollarını ve seçili Qt paketini
   doğrula. `compile_commands.json` build dizininde gelir; IDE de aynı ayarları kullanabilir.
3. Sanal cihaz özelliği yalnız referans ARM64 içindir. `example-armhf-debug` test
   binary'sini derler ama bir emülatör tanımlanmamışsa CTest cihaz testi kaydetmez.
   Qt platform eklentileri, ekran, donanım okuyucu ve watchdog için test cihazı gerekir.
4. `cmake --install ... --prefix stage/<cihaz>` sadece yerel çıktı oluşturur.
   Qt Creator'ın Run/Debug ayarlarında önce lab cihazı ve ayrı çalışma dizini
   kullan. Gerçek cihazda doğru loader, Qt plugin yolu ve gerekiyorsa grafik
   ortam değişkenlerini cihazın kiti belirlesin; bunları taşınabilir kalıba koyma.
5. Eski Qt Creator/gdbserver akışında F5 otomasyonu başlamıyorsa, önce aynı
   binary'yi lab cihazında manuel çalıştır ve aynı SDK sembolleriyle
   `gdb-multiarch` + SSH tüneli üzerinden debug bağlantısını ayrı doğrula.
   Uygulamanın Run çalışması, Debug başlatıcısının çalıştığı anlamına gelmez.
   Üretim cihazına otomatik dağıtım veya ağda açık debug portu yoktur.

Kaynaklar: [CMake toolchain rehberi](https://cmake.org/cmake/help/latest/manual/cmake-toolchains.7.html),
[Qt 6 cross-compilation](https://doc.qt.io/qt-6/cross-compiling-qt.html),
[Qt Creator: Qt sürümü tanımlama](https://doc.qt.io/qtcreator/creator-project-qmake.html).

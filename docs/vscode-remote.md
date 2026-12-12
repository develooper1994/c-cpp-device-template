# VS Code, SSH dağıtımı ve uzak debug

CMake, Ninja, Python 3.8+, OpenSSH istemcisi ve GNU `readelf` gereken Linux
geliştirme ortamı kullanılır. Windows'ta VS Code'u **Remote - WSL** ile
açıp araçları WSL içine kur. Windows native CMake derlemesi desteklenir;
bu SSH/GDB tarifi Linux/WSL içindir.

## 1. Bir kez ayarla

1. VS Code'da repo kökünü aç, önerilen **CMake Tools** ve **C/C++** eklentilerini
   kur. **CMake: Select Configure Preset** ile cihazı seç. IntelliSense,
   CMake Tools'dan derleyici, include ve define bilgilerini alır.
2. `~/.ssh/config` içinde yetkili laboratuvar cihazına bir SSH adı ver
   (örneğin `example-armhf-lab`). Anahtar ve host anahtarının parmak izini ayrı olarak
   doğrula; `ssh example-armhf-lab` ile bağlantıyı test et. Araç parolayı, üretim
   hesabını, portu ve güven düzeyini kendisi ayarlamaz. Agent forwarding
   kapalı, tanınmayan host anahtarı reddedilir.
3. Repoya alınmayan `device.local.json` dosyasını oluştur:

   ```json
   {
     "sshHost": "example-armhf-lab",
     "profile": "example-armhf",
     "buildPreset": "example-armhf-debug",
     "binary": "device-template",
     "machine": "ARM",
     "maxGlibc": "2.28",
     "sysroot": "/absolute/path/to/matching-target-sysroot",
     "gdbserver": "/usr/bin/gdbserver",
     "args": ["--device"],
     "env": {}
   }
   ```

   `profile`, build cache'teki `DEVICE_PROFILE` ile aynı olmalı.
   `buildPreset`, `build/<preset>/` altında tek yapılandırma kullanır. Qt
   örneğini test etmek için build'de uygun Qt'yi açıp `binary` alanına
   `device-template-qt` yaz. Gerekli cihaz ortam değişkenlerini
   `env` içine kendin yaz; içine anahtar veya parola koyma. `sysroot`
   yalnız debug için zorunlu. Cihaz sözleşmesi doğrulandıysa ayrıca
   `interpreter`, `floatAbi` ve `maxGlibcxx` girilebilir.

   `SDK_EXAMPLE_ARMHF_TOOLCHAIN` gibi SDK değişkenlerini VS Code başlattığın
   Linux ortamında tanımla veya [kişisel preset](devices.md) oluştur.
   Başka bir preset kullanıyorsan `buildPreset` değerini de değiştir.

## 2. Dağıt ve istersen çalıştır

**Tasks → Run Task → Device: build and deploy (SSH)**. Terminalden:

```sh
python3 tools/device.py deploy --dry-run
python3 tools/device.py deploy --build
python3 tools/device.py run
```

`--dry-run` bağlantı açmaz, derleme başlatmaz ve yerel kayıt yazmaz. Dağıtım önce ELF profilini
ve ayarlı ABI sınırlarını kontrol eder. SSH üzerinden yeni bir
`/tmp/device-template.XXXXXXXX/app` yoluna yazar; aktarım uzunluğunu ve
cihazda `sha256sum` varsa özeti doğrular. Eski binary'yi ezmez, servisi
yeniden başlatmaz ve dosyayı kendiliğinden çalıştırmaz. `run` ayrı adımdır.
Dağıtılan yol ekrana yazılır; lab testin bitince yalnız o deneme dizinini
cihazın normal bakım yöntemiyle kaldırabilirsin. `/tmp` çalıştırmaya
kapalıysa bunu zorlamadan yetkili test cihazının politikasını kontrol et.

## 3. F5 ile debug

**Run and Debug → Device: deploy + remote debug (SSH)** yapılandırmasını
seç. F5 açıkça cihaz derler ve dağıtır, aynı binary'nin yerel sembollerini
kullanır, sonra `gdbserver`ı **SSH standart girdisi/çıktısı** üzerinden
başlatır. Uzak debug için dinleme portu açılmaz. Gerekirse sorulduğunda
host'taki GDB'nin yolunu gir. Hedef ya ilk komutta ya da koyduğun
breakpoint'te durur; ilk konumdan F5/Continue ile ilerle.

Aynı akışı IDE dışında çalıştırabilirsin:

```sh
python3 tools/device.py deploy --build --debug
python3 tools/device.py debug --gdb /usr/bin/gdb-multiarch
```

Debug için **unstripped Debug/RelWithDebInfo** derleme, cihazla uyumlu
GDB, sysroot ve cihazda **stdio destekleyen gdbserver** gerekir. Özel
cihazın gdbserver'ı eskiyse önce laboratuvarda STDIO desteğini doğrula.
VS Code F5 çalışmazsa aynı binary ve ayarlarla terminal akışını dene;
böylece sorun IDE mi, SSH mı, gdbserver mı ayrılır. `.device-state/`
yalnız yerel sembol, GDB komutu ve son dağıtım kaydı içindir.

Kaynaklar: [VS Code C/C++ debug ayarları](https://code.visualstudio.com/docs/cpp/launch-json-reference),
[GDB: gdbserver ve SSH](https://www.sourceware.org/gdb/current/onlinedocs/gdb.html/Server.html).

## Lab cihazında uçtan uca kabul

Bir **yetkili lab alias'ı** ve doğrulanmış cihaz profiliyle:

```sh
python3 tools/lab_smoke.py --lab example-armhf-lab --dry-run
python3 tools/lab_smoke.py --lab example-armhf-lab --build --gdb /usr/bin/gdb-multiarch
```

İkinci komut ayrı bir geçici dosya hazırlar, örnek CLI'ın doğru profili
raporladığını ve GDB'nin `main` fonksiyonuna ulaştığını sınar. Sonunda yalnız
kendi hazırladığı geçici dosyayı kaldırır. Çalışan servise bağlanmaz ve
mevcut uygulamayı değiştirmez. Gerçek VS Code F5 davranışı IDE içinde
ayrıca gözlenmelidir.

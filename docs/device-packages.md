# Kurulum öncesi cihaz paketi doğrulaması

Paket aracı güvendiğin, daha önce derlenmiş ve test edilmiş bir CMake build'ini geçici
dizine kurup ZIP hazırlar. Ürün cihazına bağlanmaz, yüklemez veya çalışan
süreci değiştirmez.

```sh
cmake --preset linux-aarch64
cmake --build --preset linux-aarch64
ctest --preset linux-aarch64
python3 tools/package_device.py create --build-dir build/linux-aarch64 \
  --device linux-aarch64 --output device-template-linux-aarch64.zip
python3 tools/package_device.py verify device-template-linux-aarch64.zip --device linux-aarch64
```

Aynı paketi `--device example-armhf` ile doğrulamak başarısız olur. Kendi cihazında
`--device` değeri derlemenin gerçek profili olmalı; katalogda mimari
yoksa açıkça `--machine` ver. Derleme kimliği, sürüm, Git SHA (varsa)
ve her dosyanın SHA-256 değeri manifestte taşınır. Doğrulayıcı,
manifestteki kimliğin çalıştırılabilir dosyaya gömülü kimlikle aynı
olmasını da ister; eski bir binary ile yeni sürüm başlığı karışamaz. Derleme için gerekli
ABI sınırları, doğrulanmış cihaz kataloğundan alınır.

Checksum **bütünlük** kontrolüdür, göndereni doğrulamaz. Güvenilir bir
kanaldan gelen paket özeti veya imza olmadan, saldırganın değiştirebildiği
bir paket güvenilir kabul edilmez. CI referans arşivi ve ayrı SHA-256
dosyası üretir; fiziksel cihaz kabulü veya üretim dağıtımı yapmaz.

[Cihaz ve SDK kataloğu](sdk-catalog.md).

# CI/CD ve sürümleme

Normal CI Linux, Windows ve macOS’ta C/C++ testlerini, kurulu paketin tüketici
projesini ve paylaşımlı kütüphaneyi kontrol eder. Linux'ta GCC sanitizer,
varsa Qt 5/6 offscreen testleri ve açık AArch64 referans hedefi QEMU ile sınanır.
Özel cihaz SDK'ları, SSH anahtarları ve fiziksel cihazlar GitHub runner'ına verilmez.

## Yayın provası ve sürüm

1. **Actions → release → Run workflow** ile prova çalıştır. Normal CI yeniden
   kullanılır. Linux, macOS ve Windows için kurulu ağaç ZIP'i ve bir AArch64
   cihaz ZIP'i oluşur. Çıktı `verified-release-bundle` adlı artifact'tir;
   dört ZIP ve `SHA256SUMS` içerir. Prova yayın veya dağıtım yapmaz.
2. `VERSION` dosyasını `X.Y.Z` olarak güncelle. Sürüm commit'i deponun
   varsayılan dalında bulunmalı. O commit'e `vX.Y.Z` etiketi koy.
   Etiketle dosya uyuşmazsa ya da etiket aynı commit'i göstermiyorsa akış durur.
   CMake sürüm etiketi ve temiz kaynak ağacını paket derlenirken de doğrular.
3. GitHub Release istersen, önce `release` ortamını oluştur ve gerekli onayı
   veya etiket kısıtını ayarla. Depo değişkeni `DEVICE_PUBLISH_RELEASES=true`
   açıkça verilirse gelecekteki uygun tag push'ları tüm kontrollerden sonra
   yayınlar. Kapalıyken etiketler yalnızca artifact üretir. Prova ve PR
   çalıştırmaları değişken açık olsa da yayınlamaz.

Yayın işi kaynak kodu çalıştırmaz; yalnızca aynı çalıştırmanın doğrulanmış
paketlerini alır, SHA-256 değerlerini tekrar kontrol eder, uzak etiketin
commit'ini doğrular ve yeni sürüm oluşturur. Mevcut sürümü değiştirmez.
Değiştirilemez sürüm istiyorsan repo ayarını ayrıca etkinleştir. Yüklenen
paketler örnektir; checksum tek başına yayıncı kimliğini doğrulamaz.
AArch64 referans sonucu üretim cihazında çalışma, uzak dağıtım veya SDK
uyumluluğu garantisi değildir. Bkz. [cihaz paketi doğrulaması](device-packages.md).

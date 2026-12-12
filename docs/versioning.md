# Sürüm standardı

`VERSION` tek sürüm kaynağıdır: ilk değer `0.1.0`, dosya biçimi
`MAJOR.MINOR.PATCH`. Başta `v`, sıfır dolgusu veya Git eki yazılmaz.
CMake paket sürümü ve C kütüphanesinin sürüm API'si bu temel değeri döndürür.
Kamuya açık uyumluluk sözleşmesi olduğunda [SemVer](https://semver.org/spec/v2.0.0.html)
uygula: kırıcı değişiklik major, geriye uyumlu özellik minor, hata düzeltmesi
patch. `0.x` başlangıç geliştirme dönemidir; proje hazır olunca `1.0.0` seçilir.

CLI `--version` çıktısı normal bir temiz Git derlemesinde örneğin
`device-template 0.1.0+g0123456789ab`. Ek, commit SHA'sının ilk 12
karakteridir; SemVer sıralama önceliğini ve paket sürümünü değiştirmez.
Takip edilen dosyalarda değişiklik varsa `.dirty` eklenir. Git durumuna
bakılamazsa `.unknown` eklenir. Takip edilmeyen dosyalar işareti değiştirmez.
Git bulunmazsa, checkout commitsizse veya kaynaklar ZIP olarak geldiyse
`0.1.0` görünür: olmayan bir SHA uydurulmaz. Derleme zamanı veya commit
sayısı kullanılmaz.

Yayın etiketi `vMAJOR.MINOR.PATCH` biçimindedir ve aynı commit'teki
`VERSION` ile eşleşir. Mevcut etiketi aşağıdaki ayarla doğrula:

```sh
cmake --preset host-release -DDEVICE_RELEASE_TAG=v0.1.0
cmake --build --preset host-release
```

Bu doğrulama yalnız mevcut etiketi, HEAD'i ve izlenen dosyaların temizliğini
kontrol eder; etiket, GitHub Release veya cihaz sürümü oluşturmaz. Yerel
geliştirmeye dönerken `-DDEVICE_RELEASE_TAG=` ile kontrolü sıfırla.
Saha cihazı iki haneli eski sürüm kullanıyorsa ayrı ürün adaptörü ekle;
SemVer'i cihazın kurulum formatına sessizce dönüştürme.

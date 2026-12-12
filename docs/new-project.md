# Kalıptan yeni proje

Şablonun Git klonunda:

```sh
python3 tools/new_project.py acme-sensor ../acme-sensor --version 1.2.3 --device example-armhf --qt --remote
```

Hedef dizin mevcut olmamalı. Her cihaz için `--device` tekrarlanabilir;
varsayılan tüm vendor cihazlarıdır. `--no-devices` yalnız masaüstünü ve
açık AArch64 referansını tutar. `--qt` ve `--remote` seçilmediyse ilgili
kaynaklar, görevler ve CI iş/alt adımları üretilmez.

Proje adı, çalıştırılabilir hedef, paket adı ve örnek C API öneki birlikte
değişir. Yalnız şablonun **commit edilmiş** ve izinli dosyaları kullanılır:
Git geçmişi, build çıktıları, yerel cihaz/SDK ayarları veya kirli çalışma
ağacı kopyalanmaz. Yeni GitHub reposu oluşturmaz ve ağa bağlanmaz.

## Kalıp güncellemelerini takip etme

Üretilen projedeki `.template-origin.json`, hangi kalıp sürümü ve tam
Git commit'iyle, hangi cihaz/Qt/SSH seçeneklerinden üretildiğini kaydeder.
Özel repo adresi, makine yolları veya kimlik bilgileri taşımaz. Kalıp
güncellendiğinde kayıttaki commit ile yeni commit arasındaki farkı incele;
yalnız ilgili CI/SDK değişikliklerini projenin ayrı bir PR'ına taşı.
Uygulama kodunun ve cihaz ayarlarının üzerine otomatik yazılmaz.

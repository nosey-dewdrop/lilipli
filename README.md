# Lilipli

**[Mac bağlantısını indir (ZIP)](https://raw.githubusercontent.com/nosey-dewdrop/lilipli/04111129b04c8a241520cff7a38ff09e753788a2/examples/Lilipli-Mac.zip)** · [Kaynak](lilipli-ssh)

Kendi Mac’inde ZIP’i aç ve **Lilipli.command** dosyasına çift tıkla. Önceden doğrulanmış SSH hedefini seç. Bu isteğe bağlı, imzasız Terminal yardımcısı mevcut `lilipli` tmux oturumuna bağlanır. Parolayı yerel Anahtar Zinciri’ne kaydeder ve ağ kesilince bağlantıyı yeniden dener. Atölye tünelde [127.0.0.1:18765](http://127.0.0.1:18765) üzerinden açılır.

## Wander · yüzey eşleme, döküm ve ortak fizik adımı

[Atölye kaydı · 84 sn](examples/wander/assembly.mp4) · [Üç çözücü · 49 sn](examples/wander/models.mp4) · [Gerinim](examples/wander/strain.png) · [Hızlı kat](examples/wander/fold.png) · [Ölçümler ve tekrar · TXT](reports/lilipli-2026-12-17_23-28-10.txt)

[Terzi ön](examples/wander/front.json) / [kalıp](examples/wander/front.zip) · [Anny sırt](examples/wander/back.json) / [kalıp](examples/wander/back.zip) · [İzinli kopya](examples/wander/remix.json) / [kalıp](examples/wander/remix.zip) · [Tek kumaş](examples/wander/cloth.json) / [kalıp](examples/wander/cloth.zip)

**Damla’nın kabul koşulu** · Serbest çizimden düzenlenebilir, ölçülü kalıba git. Aynı belge ve işlemler atölye ile CLI’da aynı montajı üretmeli. Web teknik prototip. Ürün ve platform kararı açık. Eski eşleme sınırını aşan düzenlemeler için artık **Yüzeye bağla → Uygula** var. Öneriyi reddedebilir veya geri alabilirsin.

```sh
./setup-export
cargo build --offline --locked --release
.venv/bin/python assembly.py examples/wander/front-start.json --ops examples/wander/front-ops.json --contact continuous --steps 8 --out target/on
./launch --actor ada --port 8765
```

[Atölyede](http://127.0.0.1:8765/) çizimini düzenle, **8 adım → Dökümü ölç → En yüksek gerinime git** ile aynı üçgeni iki görünümde seç. [İşlemler](workshop.py) → [eşleme](dressform.py) → [adım ve gerinim](physics.py) → [Rust](src/frame.rs). [CLI](assembly.py) ve [web](app.py) aynı çekirdeği çağırır. Yeni çıktı dizininde design.json, metrics.json, pattern.zip, frame.json ve yerel Rust yolunda step.bin bulunur.

**İsteğe bağlı** · `sdk/build-wasm` sonrası tarayıcıda **Rust ve WASM karşılaştır**. Apple Silicon Mac’te `sdk/build-apple`, ardından `node tests/portable.mjs target/on target/step`. [Swift](sdk/Frame.swift) ve [JS](sdk/wasm.mjs) hazırlanmış montajı ilerletir. Belge, ağ ve üretim hâlâ Python gerektirir. Tek serbest panelde [NeDO](licenses/nedo.txt) karşılaştırması için `cargo build --locked --release --manifest-path sdk/nedo/Cargo.toml` çalıştırıp atölyeyi yeniden aç. Varsayılan Rust çözücüsü model gerektirmez.

**Doğrulama** · Kod `602f684`, çıktılar `e4c1396`. [Atölye](tests/atelier.py) ve [bağımsız eşleme](tests/remap.py) ön/sırt açık alanını 480,31/2,27 mm²’den sıfıra indirdi. [SDK](tests/portable.mjs) 8 adımda 232/127 düğümde 0 mm fark verdi. [Döküm testi](tests/drape.py) ve [kat testi](tests/fastfold.py) ayrı. **İlk açık iş** atölyede **Yüzey 3 · üçgen 50** (SDK dizini 49) üzerindeki %48,51 çözgü uzamasını ağ yoğunluğu ve dikiş yüküyle ayrı ayrı sınamak. Gerçek Apple mobil cihazı ve fiziksel prova doğrulanmadı.

## Önceki Wander · atölye ve bağımsız montaj

[Kesintisiz kayıt · 74 sn](examples/assembly/workshop.mp4) · [Hızlı kat karşılaştırması](examples/assembly/fastfold.png) · [Ölçümler ve kaynaklar · TXT](reports/lilipli-2026-12-17_16-25-43.txt)

[Ön çalışma](examples/assembly/result.json) / [ZIP](examples/assembly/result.zip) · [İzinli kopya](examples/assembly/remix.json) / [ZIP](examples/assembly/remix.zip) · [Sırt](examples/assembly/back.json) / [ZIP](examples/assembly/back.zip) · [Mankensiz kısmi dikiş](examples/assembly/partial.json) / [ZIP](examples/assembly/partial.zip)

**Damla’nın Wander kabulü** · Kendi çizimini düzenle, aynı sürümden ölçülü kalıp al ve aynı işlemleri tarayıcısız tekrarla. Web atölyesi teknik prototip. Ürün, görsel tasarım ve platform seçimi açık. Deneysel öz temas isteğe bağlı.

```sh
./setup-export
cargo build --offline --locked --release
.venv/bin/python assembly.py examples/assembly/start.json --ops examples/assembly/operations.json --contact continuous --steps 8 --out tekrar
./launch --actor ada --port 8765
```

[Atölyede](http://127.0.0.1:8765/) çizimini kaydet ve **Tasarımı indir** ile başlangıç JSON’unu al. Kenara mm uygula, **Sök → Dik** ile aynı aralıkları bağla. **Sürekli öz temas → Yerleşim → 8 adım** ile son çiftin açıklığını ölç. **Sürüm kaydet → İşlemleri indir** ile günlüğü al. Desteklenmeyen serbest düzenleme günlüğü kapatır. Bu durumda yeni başlangıç kaydet. JSON ve günlük birlikte gerekir. CLI yeni klasöre `design.json`, `metrics.json`, `frame.json` ve `pattern.zip` yazar. **Aç · JSON / ZIP** ile önce tasarımı, ardından eşleşen paketi seç.

**Çağrı yolu** · [Tarayıcı](web/studio.js) → [yerel API](app.py) ve [Python CLI/SDK](assembly.py) → [işlemler ve ağ](workshop.py) → [güncel yüzey ölçümü](dressform.py) → [ortak adım](physics.py) → [Rust](src/contact.rs). [Sürüm](design.py), [yerel izin](network.py) ve [üretim](production.py) aynı belgeyi okur. Birim mm. Eski Swift/C ve WASM girişleri etek örneğini kapsar.

**Doğrulama** · [428c668](https://github.com/nosey-dewdrop/lilipli/commit/428c668e845941768d5158a24226d2c037f997da) ile [atölye testi](tests/atelier.py) ve CLI iki yüzeyde aynı belge ve 8 adım sonunda 0 mm düğüm farkı verdi. Ön çalışmada 23 → 28 bağ, aynı aralıkta 6,63 → 0,13 mm açıklık. [Hızlı kat testi](tests/fastfold.py) iki geçişi de durdurdu. [Ham sonuç](examples/assembly/fastfold.json).

**Önceki sınır** · Bu kayıtta kullanıcı onaylı yüzey eşleme henüz yoktu. **Yeniden ölç** düz ölçüleri ve eşli alanı hesaplar. Ön çalışmada 480,31 mm², sırtta 2,27 mm² için gerinim bilinmiyordu. Fiziksel prova yapılmadı.

```sh
# Aşağıdaki tarayıcı komutları için requirements-test.txt ve Chromium gerekir.
.venv/bin/python tests/assembly.py
.venv/bin/python tests/fastfold.py --svg kat.svg
.venv/bin/python tests/atelier.py on --form --assembly --video
.venv/bin/python tests/atelier.py sirt --form --assembly --alt
.venv/bin/python tests/atelier.py aralik --partial
.venv/bin/python tests/atelier.py cekis --pull
```

## Önceki Wander · yüzey deneyi

[Ölçümler, kaynaklar ve tekrar komutları · TXT](reports/lilipli-2026-12-17_15-52-40.txt)

[Ön çalışma · 69 sn](examples/wander-front.mp4) · [Düzenlenebilir JSON](examples/wander-front.json) · [Kalıp ZIP](examples/wander-front.zip) · [SVG](examples/wander-front.svg)

[Sırt çalışması · 64 sn](examples/wander-back.mp4) · [Düzenlenebilir JSON](examples/wander-back.json) · [Kalıp ZIP](examples/wander-back.zip) · [SVG](examples/wander-back.svg)

**Kabul** · Kategori seçmeden farklı açılardan çizilen alanı aynı gövdede ölçülü kalıba ve simülasyona taşı. İzinli kopyanın seçili sürümünden üret. Atölye teknik prototip. Ürün akışı, estetik ve platform açık. Dönel profil eski kayıtlar için korunuyor. Yeni çizimde omuz ve sırtı ayırmak için ortak üçgen yüzey kullanılıyor.

**Dene** · `./setup-export` ve ardından `./launch --actor ada --port 8765`. [Atölyede](http://127.0.0.1:8765/) **Terzi → Omuz → 3D kalem → Alanı kapat → Kalıba aç**. Turuncu noktada aşım varsa yön ve konumla **Böl**, yeniden aç ve mavi noktayı karşılaştır. **Yedir** kararını dikiş başına ver. **Aç · JSON / ZIP** ile önce JSON’u, ardından aynı isimli ZIP’i seç. Ön çalışmada Yüzey 1 K3, sırtta Yüzey 1 K1.

[Kalem](web/space.js) → [açınım](dressform.py) → [belge ve ağ](workshop.py) → [Rust teması](src/contact.rs) → [üretim](production.py). [Anny kesitleri](licenses/anny.txt) isteğe bağlı bir gövdedir. [Yönlü gerinim referansı](licenses/garment-flattening.txt) ve [libigl](https://pypi.org/project/libigl/2.6.3/) karşılaştırması [sayısal sınamada](tests/wander.py). NumPy ile ARAP varsayılandır. LSCM kuruluysa aynı taslakta denenebilir. Hazır kalıpların düzenlenmesi için Anny, PyTorch veya libigl gerekmez.

**Temiz tekrar** · Motor [25a8ce5](https://github.com/nosey-dewdrop/lilipli/commit/25a8ce5e32cbd23de7c3388ced5c3c2494cc9526), örnekler `8d9760d`. [Tarayıcı sınaması](tests/atelier.py) boş başladı ve ayrı profilde SVG’den 156,004 ve 98,006 mm okudu. Ön çizimde aynı yerde mutlak çözgü hatası %20,26’dan %5,08’e indi. Deney bütçesi ön için ±%11 ve 9°, sırt için ±%6 ve 6°. Değerler kullanıcı ayarıdır. İşaretler ilk açınımı ölçer. Sonraki kalıp düzenlemeleri ve fiziksel uyum için yeni ölçüm gerekir.

**O turdaki açık iş** · Ayrık öz temasın hızlı katlarda kenar geçişlerini kaçırabildiği durumları sürekli çarpışma deneyiyle sınamak. Tek periyodu saran bölgeler bölünmeli. [Dokunma](tests/touch.py) Chromium benzetimi. Apple cihazı ve dikim provası açık.

```sh
# Atölye sunucusundan bağımsız, kurulum sonrası
cargo build --offline --locked --release
.venv/bin/python tests/wander.py examples/wander-front.json examples/wander-back.json
.venv/bin/python production.py examples/wander-front.json yeniden.zip
# İsteğe bağlı karşılaştırma
uv pip install --python .venv/bin/python --only-binary=:all: --no-deps scipy==1.18.1 libigl==2.6.3
.venv/bin/python tests/wander.py --igl examples/wander-front.json examples/wander-back.json
.venv/bin/python tests/wander.py --bench tailor-1 lscm
# Tarayıcı sınamaları için her seferinde yeni çıktı adı seç
uv pip install --python .venv/bin/python -r requirements-test.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/atelier.py on-kontrol --form --video
.venv/bin/python tests/atelier.py sirt-kontrol --form --alt --igl --video
.venv/bin/python tests/atelier.py acilar --views
```

## Önceki serbest atölye

[Kesintisiz kayıt · 1 dk 16 sn](examples/atelier-v2.mp4) · [Düzenlenebilir v2](examples/atelier-v2.json) · [Aynı sürümün kalıp paketi](examples/atelier-v2.zip) · [Ölçülü SVG](examples/atelier-v2.svg)

[![Kavis · üç parçanın ölçülü kalıbı](examples/atelier-v2.svg)](examples/atelier-v2.svg)

Ürün ölçütü, kategori seçmeden boş başlayıp kumaşı masada veya mankende kurmak, değiştirilen sürümü izinli bir kopyada açmak ve **aynı sürümün ölçülü dikiş kalıbını** alabilmek. Sayısal kontrol fiziksel prova yerine geçmez.

[Serbest atölyeyi aç](http://127.0.0.1:8765/) · [Eski etek akışı](http://127.0.0.1:8765/skirt)

```sh
./setup-export
./launch --actor ada --port 8765
# İkinci terminalde
./launch --actor deniz --port 8766
```

**Yeni tasarım** ile masada köşeler çizip **Kapat · Kumaş** seç. Alternatif olarak **Manken** seç, 3D kalemle noktalar koy ve **Alanı kapat** ile bitir. Döndürme düğmeleri kalemi kapatmaz. Ortak köşeler 20 mm yakınlıkta yakalanır. **Kalıba aç** ile işaretli bölgeleri birlikte aç. **Stil çiz** ile kumaşın üzerinde en az iki noktaya dokun. **Kes**, **Kes ve dik** veya **Yardımcı çizgi** seç. Dikiş için iki kenarın yüzdelerini A ve B ile belirle. Okların yönünü kontrol et. **Sürüm kaydet** sonrası **Kalıp paketi** o sürümün SVG, DXF, A4, A0 ve ölçü kaydını verir. **Keşfet · Paylaş** yerel profillerle çalışır.

[Belge ve açınım](workshop.py) · [Rust çözücüsü](src/cloth.rs) · [WebGL görünümü](web/space.js) · [Üretim](production.py) · [Tarayıcı sınaması](tests/atelier.py). Görüntüleyici [Three.js 0.180.0](https://www.npmjs.com/package/three/v/0.180.0) dağıtımının iki değiştirilmemiş modülünü içerir. [MIT bildirimi](licenses/three.txt). Açınım ve kalıp hesabı bağımsızdır.

İki profilli sınamada 189,47 mm kaynak kenarı kopyada 224,007 mm ve ikinci çalışmada 212,004 mm oldu. Birleştirilmiş çalışmada üç dikiş, diğerinde söküm sonrası iki dikiş ve bir pens sınanır. **Aç · JSON / ZIP** ile aynı sürümün ZIP dosyasını seç. Uygulama kayıt özetini ve vektörleri karşılaştırıp gerçek SVG dikiş çizgisi üzerinde kenarı ölçer. Başka sürümün paketi reddedilir. Kaydı üreten [88de4d7](https://github.com/nosey-dewdrop/lilipli/commit/88de4d78d24861bee4026b4bc35efa40bb842e81) temiz kurulumda sınandı. 1.899 karelik tarayıcı kaydında Playwright görünür kontrolleri kullanır. Aynı sekmede yerel uygulama süreçleri kapanır ve yeniden başlar. İlk sürüm boş, kaynak Ada v2 ve kopya Deniz v2. ZIP ve JSON ortak kayıt özeti `e5c62453fea5` ile başlar.

İndirdiğin örneği denemek için önce **Aç · JSON / ZIP** ile JSON’u aç. Aynı düğmeyle ZIP’i seç. **Yüzey 2 → Kenar 1** ölçüsünü kontrol et. İkinci deneme [pensli belge](examples/atelier-dart.json) ve [kalıbını](examples/atelier-dart.zip) içerir. SVG koordinatlarında iki denemenin en büyük farkı 0,000070 mm altında kaldı. Dört ondalık basamaktan gelen yuvarlama için sınır 0,0001 mm. Kenar girişinde eğri örneklemesi için 0,1 mm, sayfa ve PDF çizgi koordinatlarında 0,001 mm kullanıldı. Ölçüler dosya geometrisine aittir.

GitHub’dan geri indirilen JSON ve ZIP boş profilde yeniden açıldı. K1 kenarı 241 mm’ye değiştirilip yeni sürüme kaydedildi. Yeniden açılan pakette 241,000 mm okundu. [Koşu raporu](reports/lilipli-2026-12-17_15-00-30.txt)

Bu kayıttaki açık iş, dönel manken dışındaki çift eğrilikli vücut yüzeyleri için çözgü ve atkı bozulmasını yerel olarak ölçen açınımı sınamak. Kumaşın kendiyle çarpışması ve fiziksel prova doğrulanmadı. 390 × 844 ve 1024 × 768 dokunma kontrolleri Chromium benzetiminde çalıştı. Gerçek Apple cihazları, kalem ve çevrimiçi hesaplar sınanmadı.

Kumaşın 3D’deki geçici hareketi kalıbı değiştirmez. Kaydedilen yerleşim, iğne ve malzeme değerlerinden yeniden başlar. İlk açınımda dönel mankenin meridyen uzunluğu korunur. Atkıdaki en kötü bağıl hata %8’i aşarsa uygulama yüksekliği işaretler ve bölmeyi önerir. Bu deneysel tasarım eşiği bir kumaş standardı değildir. Düz kenar için pens eni ve boyu mm olarak girilebilir. [Sayısal sınama](tests/assembly.py) 12 Rust adımında 40 mm açıklığın dikiliyken 0 mm, sökülüyken 50,53 mm olduğunu ve kesilen kenarın iki komşudaki dikiş aralıklarını kontrol eder.

**Tekrar deneme** için Python 3.12, Rust 2024, WebGL 2 ve `./setup-export` gerekir. Tarayıcı sınaması ek olarak Playwright 1.58.0 ve Chromium kullanır. Test çıktı yolları yeni dizin olmalı.

```sh
uv pip install --python .venv/bin/python -r requirements-test.txt
.venv/bin/python -m playwright install ffmpeg
# Chromium kurulu değilse
.venv/bin/python -m playwright install chromium --only-shell
cargo build --release --locked --offline
.venv/bin/python tests/assembly.py
.venv/bin/python tests/atelier.py ../atelier-run --video
.venv/bin/python tests/atelier.py ../atelier-alt --alt
.venv/bin/python tests/touch.py ../atelier-touch
```

Dört komşu manken alanında üç dikiş ve üst üste gelmeyen masa konumları sınandı. Katlı kumaşta stil çizgisi üçgenin malzeme koordinatlarından kesime gider. Eğri kesilince kontrol üçgenine göre saklanan örnekler, dikiş aralıklarının yeniden örneklemeden kaymasını önler.

Davranış referansları [3D Pen](https://support.clo3d.com/hc/en-us/articles/115008920368-Create-3D-Pen), [Flatten](https://support.clo3d.com/hc/en-us/articles/115008890627-Flatten) ve [Edit 3D Garment](https://support.clo3d.com/hc/en-us/articles/900006940243-Edit-3D-Garment). [FashionCraft boş belge sınaması](https://github.com/opopina/fashioncraft/blob/6742fd25af68dc2ef1e5a7307729f13c4b6e6871/tests/empty_project.rs), [dikiş akışı](https://github.com/opopina/fashioncraft/blob/6742fd25af68dc2ef1e5a7307729f13c4b6e6871/docs/authoring.md) ve [kumaş yönüne duyarlı açınım](https://github.com/CorentinDumery/garment-flattening) karşılaştırma için incelendi. Bu üç projeden kod veya varlık dağıtılmıyor.

Baskıda düz çizgi kesimi, kesikli çizgi dikişi, ok iplik yönünü gösterir. D numaraları eşleşir. `>` aralık başlangıcı, `|` bitiş, `~` yedirme, P pens ve KAT kumaş katıdır. Aynı noktadaki dikişler tek etikette birleştirilir. Baskıyı gerçek boyutta al ve dikmeden önce 100 mm cetveli ölç.

## Önceki etek örneği

[Atölye](#çalıştırma) · [İki profille Keşfet](#iki-yerel-profil) · [Çizgiden kesim](#yüzeyden-dikişe) · [Bağımsız kumaş](#bağımsız-kumaş-çözücüsü) · [Referans](#boş-sahne-ve-isteğe-bağlı-referans)

A kesim bir eteğin boyunu değiştirince kalıbı ve manken üzerindeki dökümü birlikte görebilirsin. Eteği sürükleyerek döndür. Kumaşa tıkladığında seçtiğin nokta ön veya arka kalıpta işaretlenir.

| 65 cm · İlk sürüm | 47 cm · İkinci sürüm |
| --- | --- |
| [![65 cm etek ve kalıbı](screenshots/before.png)](screenshots/before.png) | [![47 cm etek ve kalıbı](screenshots/after.png)](screenshots/after.png) |

Kalıptaki küçük halkalar dört çift hizalama çentiğini gösterir. İkisi etek yanlarını, ikisi kemer ile eteğin orta noktalarını eşler. SVG’ye de aktarılırlar.

[![80 cm vücut beli, 55 cm etek, çizgili kumaş ve yüzey çizgisi](screenshots/graded.png)](screenshots/graded.png)

**Çiz** ile kumaş üzerinde çizgi çiz. İz, kalıpta ve 3D’de görünür. Kalıba tıklayarak kumaşa bir nokta ekleyebilirsin. Panel ve yerel koordinatlar kayıtta korunur. İzler varsayılan olarak yardımcı işarettir. Kesime dönüştürmek için aşağıdaki İzi kes adımını kullan. **Geri al** ve **Yinele** kaydetmeden önceki değişiklikler içindir.

**Tasarımı indir** ile alınan küçük JSON, **Tasarım aç** ile yeniden hesaplanır. Kaynak sürüm özeti korunur. Dosyadaki özet bozulmayı yakalar, yazarlık kanıtı değildir. **Favorilere ekle** ile kaydedilen sürümleri aynı yerel atölyede bulabilirsin. [SQLite kataloğu](shelf.py) güvenilen bir çağıranla okuma ve remix izinlerini sınar. Kimlik doğrulama, uzaktan paylaşım ve ödeme yoktur.

## Çalıştırma

Rust 2024 destekli kararlı Rust ve Cargo, Python 3.9+ ve modern bir tarayıcı gerekir. macOS üzerinde denendi.

```sh
git clone https://github.com/nosey-dewdrop/lilipli.git
cd lilipli
./setup-export
./launch
```

[Eski örneği aç](http://127.0.0.1:8765/skirt). **Kemer altından boy** alanına 47 yazıp **Görünümü güncelle** ve **Yeni sürüm kaydet** düğmelerine bas. Ctrl+C ile durdurup tekrar `./launch` çalıştırınca son kayıt açılır. Bu kez 58 cm dene. **Sürümler** menüsünden ilk haline dönebilirsin.

Kayıtlar yerel `.lilipli/` dizinindedir. Farklı bir klasör için `LILIPLI_HOME` tanımlanabilir. Eski etek düzenleyicisi için üçüncü taraf çalışma zamanı paketi gerekmez. PDF ve DXF için aşağıdaki üretim kurulumunu yapıp yeniden başlat.

## Motor ve testler

```sh
cargo build --offline --locked --release
target/release/lilipli 55 > etek.json
cargo test --offline --locked
python3 tests/geometry.py
```

Rust API’si `lilipli::skirt(55)` ve CLI aynı hesabı kullanır. [Kalıp](src/pattern.rs), [dikiş](src/sewing.rs), [manken](src/form.rs), [kumaş](src/physics.rs) ve [görüntüleme](web/view.js) ayrı modüllerdir.

[Dikiş eşleme modülü](src/matching.rs) iki kenar zincirinin uzunluklarını, büzgü oranını ve bolluğu metre cinsinden ölçer. Çentikleri eşlerken kenar yönünü hesaba katar. Örnek etekte oran 1, bolluk 0 ve geometrik eşleme toleransı 0,1 mm’dir.

Tarayıcı testi için Node.js 22 ve Chrome veya Chromium gerekir. Gerekirse `CHROME` değişkenine tarayıcının çalıştırılabilir dosyasını ver. `tests/run ../lilipli-test-01` yeni bir çıktı dizininde kayıt, yeniden açma, ikinci düzenleme ve hatalı giriş davranışını sınar.

Bu eski örnek yalnızca 40–75 cm aralığında tam sayı boyları ve referans manken veya 68–90 cm bel çevresi destekler. Tekil SVG dikiş payı içermez. Kumaş kalibre edilmedi. Simülasyon fiziksel prova yerine geçmez.

## Üretim paketi

Aşağıdaki isteğe bağlı yol Python 3.12 ve uv veya pip kullanır. Kurulumda sabitlenmiş paketler indirilir. Rust motoru bunlardan bağımsızdır.

```sh
./setup-export
cargo build --offline --locked --release
target/release/lilipli 55 80 firm > etek.json
.venv/bin/python production.py etek.json kalip.zip --width 1500 --allowance 10
```

55 cm boy, 80 cm vücut beli, 4 cm bolluk ve tok kumaş örneği. Kumaş seçenekleri `soft` ve `firm`. Yerleşim en ve pay değerleri mm cinsindendir. Arşiv kesim hattı, dikiş çizgisi, iplik yönü, çentikler, SVG, DXF, A0 ve A4 sayfaları ile yerleşim kaydını içerir. %100 ölçekte basıp 100 mm cetveli kontrol et. Düz sıra yerleşimi fireyi en aza indirmez. Tek tip pay, fermuar ve katlama gibi üretim ayrıntılarını kapsamaz.

[Shapely 2.1.2](https://pypi.org/project/shapely/2.1.2/) ve GEOS ofset ve kısıtlı üçgenleme, [ezdxf 1.4.3](https://pypi.org/project/ezdxf/1.4.3/) DXF, [ReportLab 4.4.4](https://pypi.org/project/reportlab/4.4.4/) PDF için [production.py](production.py) tarafından çağrılır. Özgün bildirimler [licenses](licenses) altında. Testte PDF okumak için [pypdf 6.6.2](https://pypi.org/project/pypdf/6.6.2/) kullanılır.

```sh
uv pip install --python .venv/bin/python -r requirements-test.txt
.venv/bin/python tests/exports.py
```

## Döküm öncesi yükseklik tahmini

`python3 estimate.py 80 soft 58` komutu 80 cm vücut beli, yumuşak kumaş ve 58 cm etek için ortalama etek ucu yüksekliğini mm olarak tahmin eder. 60 sentetik çözüme uydurulan küçük regresyonun, eğitimde bulunmayan üç bedenin 30 simülasyonundaki ortalama mutlak hatası 0,25 mm oldu. Doğrusal modelde 0,96 mm, yerçekimi altında hiç esnemeyen dik boy hesabında 3,90 mm ölçüldü. Bunlar yalnızca bu çözücünün hesaplarına göre farklardır. Fiziksel giysi ölçümü yapılmadı. 3D geometri her zaman fizik motorundan gelir.

```sh
python3 tests/sample.py tarama.jsonl
.venv/bin/python tests/train.py tarama.jsonl yeni-model.json
```

## Swift ve WebAssembly

Mac’te Swift örneği aynı Rust motorunu [C başlığı](sdk/lilipli.h) üzerinden çağırır. Belleği motor yönetir. Sonucu aynı iş parçacığındaki sonraki çağrıdan önce kopyala.

```sh
cargo rustc --lib --release --offline --locked --crate-type staticlib
swiftc -import-objc-header sdk/lilipli.h sdk/Smoke.swift target/release/liblilipli.a -o target/swift-smoke
./target/swift-smoke
```

[JavaScript SDK](sdk/wasm.mjs) için Rust’ta wasm32-unknown-unknown hedefi gerekir. Aşağıdaki test Node’da iki çözümün tüm köşelerini yerel CLI ile karşılaştırır.

```sh
cargo build --release --locked --offline
rustc --edition=2024 --target wasm32-unknown-unknown --crate-type cdylib -O src/lib.rs -o target/lilipli.wasm
node tests/wasm.mjs target/lilipli.wasm target/release/lilipli
```

Tarayıcıda `const solve = await createEngine(await (await fetch("lilipli.wasm")).arrayBuffer())` sonrasında `solve(55, 80, "firm")` kullanılır. Hesap eşzamanlıdır. Arayüzde kullanım için ayrı bir Worker önerilir. Atölye hâlen sunucudaki yerel CLI’ı kullanır. iOS ve simülatör için statik kütüphane derlendi. Cihazda denenmedi.

## Yüzey ve kayıt sınamaları

```sh
node tests/surface.mjs
python3 tests/records.py
EXTENDED=1 tests/run ../lilipli-genis-01
```

Son komut üretim kurulumunu ve boş bir çıktı yolu gerektirir. Gerçek motoru ve Chromium’u yeniden başlatır. [390 px](screenshots/phone.png) ve [820 px](screenshots/tablet.png) görüntüleri Chromium’da boyut ve kalem basıncı benzetimiyle alındı. Apple Pencil ve Safari henüz sınanmadı.

**Orta dikişle 6 parça** seçeneği yalnızca üretim paketini değiştirir. [Örnek SVG](examples/centre.svg) 55 cm boy ve 80 cm bel için atölyeden çıkarıldı. [Kesim modülü](cutting.py) iki etek panelini ortadan ayırır. Yeni dikişleri ve kemer bağlantılarını `layout.json` içinde `joins` ve `cut_chains` alanlarına yazar. Asıl dört parça ve 3D simülasyon korunur. Ek dikişlerin sertliği simüle edilmez.

```sh
target/release/lilipli 55 80 firm > etek.json
.venv/bin/python production.py etek.json dar.zip --width 500 --centre
```

500 mm eninde ruloya bu örneğin tek parça ön paneli sığmaz. Altı parçalı yerleşim 10 mm payla yaklaşık 2608 mm uzunluk ister. Yıkama çekmesi, desen eşleme ve kumaş kenar payı bu hesaba girmez.

## İzinli kopya deneyi

[Tasarım aç ile yüklenebilen örnek](examples/stripe.json) sentetik kalem izi taşır. Aşağıdaki yerel deneyi yeni bir SQLite dosyasında çalıştır. Önce `cargo build --release --locked --offline` ile motoru derle.

```sh
key=$(python3 shelf.py demo.sqlite tasarimci put Cizgili examples/stripe.json)
python3 shelf.py demo.sqlite tasarimci grant "$key" terzi remix
copy=$(python3 shelf.py demo.sqlite terzi fork "$key" Uyarlama 59)
python3 shelf.py demo.sqlite terzi credit "$copy"
python3 shelf.py demo.sqlite terzi read "$copy" > yeni.lilipli.json
```

**Tasarım aç** ile `yeni.lilipli.json` dosyasını seç. Kaynak 55 cm, yeni kopya 59 cm olur. İzin yalnız o kayıt içindir. Kopya yeni izin dağıtmaz. Kaynak sürümün katalog kimliği ve üreticisi yerel katalogdan sorgulanır. CLI aktör adına güvenir. JSON dosyasına erişen kişinin davranışını denetlemez.

## 3D dosyası

[GLB örneği](examples/stripe.glb) · [Three.js ile yeniden açılmış görüntü](screenshots/glb.png)

**3D indir · GLB** kayıtlı sürümün yedi ağını, dikiş çiftlerini, sürüm özetini ve varsa çizgili kumaşın gömülü dokusunu taşır. Yardımcı çizim ve düzenleme için JSON kullan. [scene.py](scene.py) [Trimesh 5.2.5](https://pypi.org/project/trimesh/5.2.5/) ile GLB yazar. [MIT bildirimi](licenses/trimesh.md) paketten alındı. NumPy ve Pillow da kurulumda sabitlenmiştir.

```sh
./setup-export
cargo build --offline --locked --release
target/release/lilipli 55 80 firm > etek.json
.venv/bin/python scene.py etek.json etek.glb
.venv/bin/python tests/glb.py
```

CLI girdisi düz renktir. Çizgili dosya için atölyede **Desen → Çizgili** seçip yeni sürüm kaydet.

## İki yerel profil

Aynı klonda iki terminalde ayrı ayrı çalıştır.

```sh
./launch --actor ada --port 8765
./launch --actor deniz --port 8766
```

[İlk profil](http://127.0.0.1:8765) ve [ikinci profil](http://127.0.0.1:8766) farklı sürüm klasörleri kullanır. Ortak SQLite kataloğunu [network.py](network.py) yönetir. Profil adını süreç belirler. Bu yalnızca yerel sınamadır. İki porta erişebilen biri iki profili de kullanabilir. Gerçek oturum, çevrimiçi yayın ve ödeme yoktur.

`python3 tests/network_flow.py` geçici dizinde iki yerel profil açar. Görünürlük, arama, takip, koleksiyon, yayımlanan sürümden türetme, yeni süreçte devam ve tek sürüme bağlı deneme makbuzunu sınar. Makbuz üretimi HTTP üzerinden kapalıdır.

[Keşfet görünümü](screenshots/discover.png) için Ada profilinde tasarıma ad ver. **Yerel ağ** ve **Kopyaya izin ver** seçip **Sürümü paylaş** düğmesine bas. Deniz profilinde **Ara** ile güncelle. **Gardıroba ekle**, **Takip et**, **Kopyamı aç** seçeneklerini dene. Yeni boyu kaydedince kaynak atfı görünür. **Yalnız ben** seçeneği yerel profilin özel kaydıdır.

`SOCIAL=1 tests/run ../lilipli-sosyal-01` iki profilin tarayıcı kontrollerini sınar. Keşfet çizimi kayıtlı ağın önden dış sınırını küçültür. Görsel bir önizlemedir, ölçü almak için kullanma.

## Yüzeyden dikişe

[Kesilmiş tasarım](examples/cut.json) · [Aynı sürümün beş parçalı SVG çıktısı](examples/cut.svg)

`./setup-export` sonrasında **Tasarım aç** ile `examples/cut.json` dosyasını yükle. Boyu 62 cm yap ve yeni sürüm kaydet. `.venv/bin/python tests/transfer.py` eski SVG’yi yeniden üretir, ölçüsüyle geometrisi uyuşmayan paketi reddeder ve ilk kaydı koruyarak boyu değiştirir.

[Çizgi ve kalıp](screenshots/cut.png) · `./setup-export` gerekir. **Tasarım aç** ile `examples/stripe.json` dosyasını seç. **İzi kes** son çizgiyi panel boyunca iki yana uzatır. **Geri al**, **Yinele**, **Yeni sürüm kaydet** ve **PDF + DXF + SVG** ile dene. Kaydedilmiş kesimde **İze dön** ile tekrar yardımcı çizgiye çevirebilirsin.

[panels.py](panels.py) içindeki `transverse(panel, grid, points)` metre cinsinden panel ve malzeme ızgarasını alır. Soldan sağa veya ters yönde tek değerli bir çizgiyi ızgara sütunlarında örnekler. İki uç sabit bağıl yükseklikte kenarlara uzar. Genişliğin en az %15’ini çiz ve en üst ve alt %5’ten kaçın. Her parçada tek kesim desteklenir. Bu üretim değişikliği parça kimliklerini, çentikleri ve dikiş zincirlerini günceller. Temel ağ korunur. GLB ve dökümde yeni dikişin sertliği modellenmez.

```sh
.venv/bin/python tests/panel_cut.py
WITH_CUT=1 python3 tests/network_flow.py
EXTENDED=1 SOCIAL=1 tests/run ../lilipli-kesim-01
```

## Boş sahne ve isteğe bağlı referans

**Yeni tasarım** içinden **Boş sahne** ve **Ölçülerden etek ekle** ile çizgisiz, bağımsız bir sürüm oluştur. Dosya, kopya ve ölçü girişleri fotoğrafsız çalışır.

Düz serili etekte kemer altı ile etek ucunu çevreleyen dikdörtgeni iki tıklamayla seç. **Ölçeğin iki ucu** ile aynı düzlemdeki cetvelin iki noktasını işaretle ve bilinen uzunluğu gir. **Boyu yeni eteğe uygula** yalnız seçili yüksekliği en yakın tam cm’ye yuvarlar. Beden ve kumaş ayarlarını sen seçersin. Arka parça simetrik kabul edilir. Giyilmiş giysiden cm üretilmez. Kâğıt seçimi yalnız ölçüm içindir. Perspektif düzeltmesi ve fotoğraftaki giysinin bütün parçalarını çıkarma yoktur.

**Sınırı bul** ile en fazla 640 px RGB görüntü yerel sunucuya gönderilir. Özgün dosya, konum bilgisi ve görüntü kayda eklenmez. Sınır önerisini iki köşeye tıklayarak değiştirebilirsin. Renk farkı ve CLI için `./setup-export` gerekir. CLI ölçeği piksel ve cm sırasındadır.

```sh
.venv/bin/python tests/reference_flow.py
.venv/bin/python reference.py giysi.jpg --kind flat --scale 421 49
```

[referans modülü](reference.py) renk farkı ve Otsu eşiği ile çalışabilir. İsteğe bağlı U²-NetP yolu [rembg oturumunun](https://github.com/danielgatis/rembg/blob/7909db1d21ee9e4955f7607eade3f9ee7578b1b6/rembg/sessions/u2netp.py) giriş normalizasyonu ve maske yöntemini uyarlar. [MIT bildirimi](licenses/rembg.txt) korunur. [ONNX Runtime](https://pypi.org/project/onnxruntime/1.23.2/) CPU üzerinde kullanılır. [Harici ağırlık](https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx) ve eğitim verisi dağıtılmaz. Kullanma hakkına sahip olduğun yerel dosyayı `LILIPLI_U2NETP` ile göster. Beklenen SHA-256 `reference.py` içindedir.

```sh
uv pip install --python .venv/bin/python --require-hashes -r requirements-vision.txt
LILIPLI_U2NETP="$PWD/u2netp.onnx" .venv/bin/python tests/reference_flow.py
```

## Bağımsız kumaş çözücüsü

[cloth::drape](src/cloth.rs) konumları, metre cinsinden kısıtları, sabitleme maskesini, adım ve çözüm geçişi sayılarını, sönüm katsayısını ve temas işlevini çağırandan alır. Kalıp, etek, tarayıcı veya Python gerektirmez. [Açık kenarlı önlük göğüslüğü](examples/apron.rs) üst iki köşeden sabitlenir ve bir düzlemle temas eder.

```sh
cargo run --release --offline --locked --example apron > apron.obj
```

425 köşe, 384 dörtgen. Aynı 180 adımda 16 geçişle en büyük mutlak boy değişimi %12,37, 96 geçişle %2,44 ölçüldü. Bu değerler yalnızca sert bağlar için sayısal kısıt hatasıdır. Malzeme kalibrasyonu yapılmadı.

## Açılımı değiştir

[Kaydedilmiş kesimde geniş açılım](screenshots/wide.png). Aynı 55 cm boy ve 80 cm vücut belinde **Dar**, **Klasik**, **Geniş** seçenekleri etek çevresini sırasıyla yaklaşık 150,0, 174,2 ve 198,4 cm yapar. Kemer 84 cm kalır. Açılım dikişleri ve yüzey izlerini koruyarak 2D sektörü ve 3D bağların dinlenme uzunluklarını değiştirir. Tahmin modeli yalnız klasik açılımda çalışır.

```sh
cargo build --offline --locked --release
target/release/lilipli 55 80 firm 104 > genis.json
python3 tests/flare.py
```

Rust `draft`, C `lilipli_draft_json` ve JavaScript SDK son parametre olarak panel açısını radyanın yüzde biri cinsinden alır. Desteklenen değerler 60, 82 ve 104. Eski çağrılar ve eski dosyalar 82 kullanır.

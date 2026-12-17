# Lilipli

A kesim bir eteğin boyunu değiştirince kalıbı ve manken üzerindeki dökümü birlikte görebilirsin. Eteği sürükleyerek döndür. Kumaşa tıkladığında seçtiğin nokta ön veya arka kalıpta işaretlenir.

| 65 cm · İlk sürüm | 47 cm · İkinci sürüm |
| --- | --- |
| [![65 cm etek ve kalıbı](screenshots/before.png)](screenshots/before.png) | [![47 cm etek ve kalıbı](screenshots/after.png)](screenshots/after.png) |

Kalıptaki küçük halkalar dört çift hizalama çentiğini gösterir. İkisi etek yanlarını, ikisi kemer ile eteğin orta noktalarını eşler. SVG’ye de aktarılırlar.

## Çalıştırma

Rust 2024 destekli kararlı Rust ve Cargo, Python 3.9+ ve modern bir tarayıcı gerekir. macOS üzerinde denendi.

```sh
git clone https://github.com/nosey-dewdrop/lilipli.git
cd lilipli
./launch
```

[Atölyeyi aç](http://127.0.0.1:8765). **Kemer altından boy** alanına 47 yazıp **Görünümü güncelle** ve **Yeni sürüm kaydet** düğmelerine bas. Ctrl+C ile durdurup tekrar `./launch` çalıştırınca son kayıt açılır. Bu kez 58 cm dene. **Sürümler** menüsünden ilk haline dönebilirsin.

Kayıtlar yerel `.lilipli/` dizinindedir. Farklı bir klasör için `LILIPLI_HOME` tanımlanabilir. Üçüncü taraf çalışma zamanı paketi gerekmez.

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

Bu prototip yalnızca 40–75 cm aralığında tam sayı boyları ve sabit bir mankeni destekler. SVG dikiş payı içermez. Kumaş kalibre edilmedi. Simülasyon fiziksel prova yerine geçmez.

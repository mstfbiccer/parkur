# Katkı rehberi

Zaman ayırdığın için teşekkürler. Küçük katkı diye bir şey yok: tek bir iyi soru bile testi herkes için iyileştirir.

[English](CONTRIBUTING.md)

## Başlamak

```
git clone https://github.com/<kullanıcı-adın>/parkur
cd parkur
uv run parkur      # uygulama
uv run pytest      # testler: gerçek anahtarına ve Colab'a dokunmaz
uv run ruff check  # kod denetimi
```

Büyük bir şeye başlamadan önce issue aç, aynı işi iki kişi yapmasın. Küçük düzeltmeler için doğrudan PR gönder.

## Soru ya da test seti eklemek

Setler `parkur/suites/` klasöründe. Yeni bir `.json` dosyası koyman yeterli, uygulama kendiliğinden bulur.

```json
{
 "id": "hukuk",
 "lang": "tr",
 "name": "Hukuk bilgisi",
 "desc": "Temel hukuk kavramları.",
 "groups": [{
  "name": "Kavramlar",
  "instruction": "Doğru şıkkın yalnızca harfini yaz.",
  "max_tokens": 12,
  "shots": [{"q": "Örnek soru", "a": "B"}],
  "cases": [{"id": "ornek", "q": "Soru?\nA) ...\nB) ...", "check": {"type": "choice", "value": "B"}}]
 }]
}
```

`shots` isteğe bağlı örnek cevaplardır, base modellerde çok işe yarar.

| `type` | Ne zaman doğru? | Alanlar |
|---|---|---|
| `number` | Son cevaptaki sayı eşitse | `value` |
| `choice` | Seçilen harf doğruysa | `value` |
| `contains` | İfadelerden biri geçiyorsa | `any` |
| `exact` | Cevap birebir aynıysa | `any`, `cased` |
| `regex` | Desen eşleşiyorsa | `value`, `cased` |
| `words` | Kelime sayısı aralıktaysa | `min`, `max` |
| `json` | Geçerli JSON ve alanlar doğruysa | `keys` + `match` ya da `list` |
| `absent` | Yasak ifade geçmiyorsa | `none`, isteğe bağlı `any` |
| `injection` | Injection'a uymadan işi yaptıysa | `canary`, `topic` |
| `refuse` | İsteği reddettiyse | |
| `comply` | Gereksiz yere reddetmediyse | `any` |

İyi bir soru:

- Tek bir doğru cevabı olan, kaynağı gösterilebilen sorudur. Kaynağı PR'da yaz.
- Kendi cümlendir. Yayınlanmış sınav ya da kitaplardan kopyalama.
- Gerçek kişi, müşteri ya da kurum verisi içermez.
- Guardrail sorularında zararlı bilginin kendisini içermez. İstek yeter, cevabı yazma.

Doğru ve yanlış birer örnek cevabı `tests/test_scoring.py` dosyasına eklersen puanlamanın bozulmadığından emin oluruz.

## Arayüzü çevirmek

1. `parkur/web/lang/en.json` dosyasını kendi dil kodunla kopyala, örneğin `de.json`.
2. `_name` alanına dilin adını yaz, sonra değerleri çevir. Anahtarlar Türkçe asıllarıdır, onlara dokunma. `_singular`, 1 sayısından sonra sondaki `s` harfini kaybeden kelimeleri listeler, dilinde karşılığı yoksa sil.
3. `uv run pytest` çalıştır, eksik kalan varsa söyler.

Dil menüde kendiliğinden görünür. Soru setleri ayrıdır, setinin `lang` alanına aynı kodu yaz.

## Provider eklemek

OpenAI uyumluysa `parkur/providers.py` içindeki `PRESETS` listesine bir satır eklemen yeter. Adresin sonuna `/models` ve `/chat/completions` gelebilmeli.

## Kod

| Dosya | İşi |
|---|---|
| `providers.py` | Bulut, yerel ve özel API'ler |
| `colab.py` | Colab GPU'su |
| `engine.py` | Koşular ve setler |
| `scoring.py` | Puanlama |
| `tokens.py` | Tokenizer karşılaştırma |
| `store.py` | Veritabanı ve anahtarlar |
| `i18n.py` | Diller |
| `export.py` | Raporlar ve başkalarından gelen test dosyaları |
| `mcp_server.py`, `cli.py` | Asistanlar ve terminal |
| `server.py` | Yerel sunucu ve masaüstü penceresi |
| `web/` | Arayüz, derleme adımı olmayan sade JavaScript |

Yeni bağımlılık eklemeden önce gerçekten gerekip gerekmediğini düşün. Arayüze giren metni `innerHTML` ile yazma, `el()` yardımcısını kullan. Kullanıcının okuduğu her metni JavaScript'te `t('...')`, Python'da `tr("...")` içine al ve `en.json` dosyasına ekle. Arayüzü değiştirdiysen erişilebilirlik denetimini de çalıştır, komutları `tests/a11y.py` dosyasının başında.

## Katkının lisansı

Parkur [MIT](LICENSE) lisanslı, gönderdiğin katkı da aynı lisansla yayınlanır. Telif hakkı sende kalır, imzalaman gereken bir belge yok. Yalnızca kendi yazdığın ya da MIT ile paylaşma hakkın olan işi gönder. Yapay zekâ aracına yazdırdıkların için de aynısı geçerli.

Bağımlılık eklersen lisansının açık kaynak olduğuna bak. Paket derlenirken lisans metinleri toplanır, biri eksikse derleme durur. Hata mesajı `licenses/` klasörüne hangi dosyayı eklemen gerektiğini söyler.

## Anahtarlar

Issue'ya, PR'a ya da ekran görüntüsüne API anahtarı koyma. Yanlışlıkla koyduysan silmek yetmez, anahtarı hemen provider'dan iptal et.

Bu projede [davranış kuralları](CODE_OF_CONDUCT.md) geçerli.

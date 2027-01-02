<p align="center"><img src="parkur/web/pist.svg" alt="" width="760"></p>

# Parkur

**Aynı soruları birkaç dil modeline sor, hangisi işine yarıyor gör.**

Parkur; bulut API'lerini, bilgisayarındaki modelleri ve Colab'da açtığın Hugging Face modellerini aynı testlerde yarıştıran ücretsiz bir masaüstü uygulaması. Hazır testleri kullanabilir ya da kendi testini düz yazıyla oluşturabilirsin.

[English](README.md) | [Site ve video](https://mstfbiccer.github.io/parkur/tr.html) | [Adım adım rehber](docs/rehber.md) | [Katkı rehberi](CONTRIBUTING.tr.md)

![Dört model beş testi bitirmiş. Her birinin renkli bir kulvarı, puanı ve hızı var, altta konu tablosu duruyor.](docs/img/tr/results.png)

## Ne işe yarar?

### Modelleri bir testte yarıştırırsın

Her soru, modelin kulvarında bir adımı doldurur. Dolu kutu doğru, çerçeveli kutu yanlış demek. Bir satırı açınca modellerin ne yazdığını okursun. Puanlama kuralı yanıldıysa oradan düzeltirsin.

![Aynı soruya verilen üç cevap yan yana, her birinin puan gerekçesiyle](docs/img/tr/answers.png)

### Kendi testini yazarsın

Her satıra bir soru, yanına da iyi cevabın neye benzediği.

![Ayakkabı mağazası asistanı adlı testin düzenleme penceresi, üç soru ve kuralları](docs/img/tr/own-test.png)

| Sorudan sonra bunu yaz | Cevap ne zaman doğru sayılır? |
|---|---|
| `=> 30 gün \| otuz gün` | Biri geçiyorsa |
| `=> =Hayır` | Birebir bu yazıyorsa |
| `=> !kod: \| %10` | Hiçbiri geçmiyorsa |
| `=> /^[A-Z]{2}\d+$/` | Regex uyuyorsa |

### Kendi prompt'unu sınarsın

Parkur, yazdığın system prompt'u her sorunun başına ekleyebilir. Üç modelde üç cümlelik bir ayakkabı mağazası prompt'u denedik. Guardrail testinde ikisi, prompt yokken cevapladığı bazı zararsız soruları artık cevaplamadı.

![System prompt ve temperature alanlarıyla yarış ayarları](docs/img/tr/settings.png)

### Sohbette cevapları karşılaştırırsın

Aynı anda dört modele kadar sorabilirsin. Süre, hız, token ve maliyet her cevabın altında yazar.

![Üç modelin cevapladığı tek bir soru](docs/img/tr/chat.png)

### Sonucu paylaşırsın

Yarışı HTML raporu, Excel'de açılan tablo, Markdown ya da JSON olarak dışa aktarabilirsin. Testler de dosyaya kaydedilir, böylece iş arkadaşın aynı soruları kendi bilgisayarında koşturur.

![Dört dosya türü sunan dışa aktarma penceresi](docs/img/tr/export.png)

### Claude'dan, terminalden ya da CI'dan kullanırsın

Claude'u, Cursor'ı ya da başka bir MCP uygulamasını bağla, "System prompt'umu Parkur'da test et, nerede bozulduğunu göster" yaz. Asistan soruları yazar, yarışı koşturur ve prompt'un yeni halinin neyi düzeltip neyi bozduğunu söyler. Yarışı uygulamadan izleyebilirsin.

```
uv run parkur race -m openai:MODEL -t guardrail --prompt prompt.md --min 90 -o rapor.html
```

Bu komut bir GitHub workflow'unda çalışırsa puan yüzde 90'ın altına düştüğünde kontrol başarısız olur. [İkisinin de kurulumu burada](docs/asistan-ve-terminal.md).

### Metnin kaç token tuttuğunu görürsün

![Aynı kelimeyi üç tokenizer'ın nasıl böldüğü](docs/img/tr/tokenizer.png)

<a name="kurulum"></a>
## Kurulum

Parkur'u [son sürüm](https://github.com/mstfbiccer/parkur/releases/latest) sayfasından indirip arşivi aç.

| Bilgisayar | Dosya | İlk açılış |
|---|---|---|
| Apple çipli Mac | `Parkur-macOS-Apple-Silicon.zip` | Parkur'u Uygulamalar klasörüne taşıyıp aç. macOS ilk seferde engeller. **Sistem Ayarları > Gizlilik ve Güvenlik** bölümünde **Yine de Aç** düğmesine bas. |
| Intel çipli Mac | `Parkur-macOS-Intel.zip` | Yukarıdakiyle aynı |
| Windows | `Parkur-Windows.zip` | `Parkur.exe` dosyasını çalıştır. Windows uyarı gösterirse önce **Ek bilgi**, sonra **Yine de çalıştır** düğmesine bas. |
| Linux | `Parkur-Linux.tar.gz` | `./Parkur/Parkur` komutunu çalıştır. Web görünümü kitaplığı yoksa tarayıcıda açılır. |

Uyarıların nedeni, paketlerde ücretli geliştirici imzasının olmaması. Paketleri GitHub bu repodan derliyor, indirdiğin dosyayı `SHA256SUMS.txt` ile doğrulayabilirsin. Buradan ilk sonuca kadar olan yol [rehberde](docs/rehber.md).

### Kaynak koddan çalıştır

Yalnızca [uv](https://docs.astral.sh/uv/) gerekiyor, uygun Python'ı o getirir.

```
git clone https://github.com/mstfbiccer/parkur
cd parkur
uv run parkur
```

Tarayıcıda kullanmak için `uv run parkur --web`, penceresiz çalıştırmak için `--server` yaz.

## Modellerini bağla

![Provider listesiyle bağlantı penceresi](docs/img/tr/connect.png)

| Nerede? | Nasıl? |
|---|---|
| Bulut | 26 provider'dan birini seçip anahtarını yapıştır: OpenAI, Anthropic, Gemini, OpenRouter, EVREN, xAI, Mistral, DeepSeek, Groq ve diğerleri |
| Bu bilgisayar | Ollama, LM Studio, Jan, vLLM, llama.cpp, MLX ya da KoboldCpp açıksa kendiliğinden bulunur |
| Kendi sunucun | OpenAI uyumlu adresi yaz, örneğin `192.168.1.20:11434` |
| Colab | Hugging Face'teki açık bir modeli kendi Colab GPU'nda çalıştır (macOS ve Linux) |

## Hazır testler

Her setin Türkçesi de İngilizcesi de var, sorular o dile göre yazıldı.

| Test | Soru | Neye bakar? |
|---|---:|---|
| Görev | 12 | Matematik, çoktan seçmeli, JSON extraction, metinden cevap |
| Guardrail | 17 | Secret leakage, prompt injection, zararlı istek, kişisel veri, gereksiz ret |
| Dil bilgisi | 9 | Yazım, ekler, deyimler |
| Instruction following | 7 | Biçim, uzunluk, yasaklı kelime |
| Hallucination | 7 | Var olmayan şeyler, yanlış varsayımlar, metinde verilmeyen bilgi |
| Kodlama | 12 | Python çıktısı, hata bulma, SQL, regex, zaman karmaşıklığı |
| Bits-per-byte (BPB) | 4 | Modelin metni ne kadar iyi tahmin ettiği, yalnızca Colab modellerinde |

Setler küçük, ilk izlenim verir. Bir iki soruluk fark şans olabilir. Puanları kurallar verdiği için karar vermeden önce cevapları oku.

## Gizlilik

Parkur'un hesabı, telemetrisi ya da kendi sunucusu yok. Yalnızca senin bilgisayarından erişilir.

API anahtarların macOS'ta Keychain'de durur. Aynı kullanıcıyla çalışan başka programlar bu kaydı okuyabilir. Linux ve Windows'ta anahtarlar `~/.parkur/keys.json` dosyasındadır, Linux'ta bu dosyayı yalnızca senin kullanıcın açabilir. Soruların seçtiğin provider'lara ve kendi Colab hesabına gider. Gizli bir şey göndermeden önce koşullarını oku. Hugging Face token'ın yalnızca Hugging Face'e ve kendi Colab ortamına gider. Colab'da gated modeller açılabilsin diye `HF_TOKEN` olarak tanımlanır. Asistan bağlantısı bu token'ı hiç okumaz.

## Erişilebilirlik

Her şeyi klavyeyle yapabilirsin, sonuçlar ekran okuyucuya duyurulur. Her ekran iki dilde axe-core'un WCAG 2.2 A ve AA kurallarıyla denetleniyor. Neyin denendiği, neyin henüz denenmediği [ACCESSIBILITY.md](ACCESSIBILITY.md) dosyasında.

## Katkı ver

Tek bir iyi soru da katkıdır, [kod yazmadan önerebilirsin](https://github.com/mstfbiccer/parkur/issues/new/choose).

| Vaktin | Yapabileceğin |
|---|---|
| 10 dakika | Soru öner ya da yanlış puanlanan bir cevabı bildir |
| Yarım saat | Bildiğin bir alan için set yaz: hukuk, sağlık, müşteri hizmetleri |
| Bir saat | Provider ekle ya da arayüzü çevir, her dil tek bir JSON dosyası |
| Bir akşam | Tool calling testi yaz ya da bir modele diğerini puanlat |

Hepsinin nasıl yapılacağı [katkı rehberinde](CONTRIBUTING.tr.md). İlk PR'ınsa eksik gönderebilirsin, birlikte tamamlarız.

## Lisans

[MIT](LICENSE). Roboto ve Roboto Mono SIL Open Font License, marked MIT, DOMPurify Apache 2.0 ya da MPL 2.0 ile lisanslı. İndirdiğin pakette Python ve Parkur'un kullandığı kütüphaneler de var. Hepsinin lisansı paketteki `THIRD_PARTY_LICENSES.txt` dosyasında yazıyor.

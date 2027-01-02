# Parkur'u Claude'dan, terminalden ve CI'dan kullan

Uygulama, asistan ve terminal aynı kadroyu ve aynı yarış listesini kullanır. Yarışı nereden başlatırsan başlat, uygulamada görünür.

## Claude ve diğer asistanlar

Parkur'un bir MCP sunucusu var, yani sohbetin ortasında yarış isteyebilirsin. Uygulamada **Modeller** sayfasını açıp **Asistana bağla** düğmesine bas. Claude Code için gereken komutu, Claude Desktop, Cursor ve diğer MCP uygulamaları için de ayarları hazır verir.

![Claude Code komutunu ve diğer uygulamaların ayarlarını gösteren pencere](img/tr/assistant.png)

Sonra öğrenmek istediğini yaz:

- "System prompt'um bu. Parkur'da test et, nerede bozulduğunu göster."
- "Destek e-postalarını ayırmak için modellerimden hangisi yeterli, kaça gelir?"
- "Prompt'u geçecek hale getir, sonra başka bir şeyi bozmadığını kontrol et."

Asistan soruları seninle birlikte yazar, yarışı başlatır, yanlış cevapları okuyup sonucu önceki yarışla karşılaştırır. 300 istekten büyük yarışlar için önce senden onay ister.

| Araç | Ne yapar? |
|---|---|
| `list_models`, `list_tests` | Yarışabilecek modelleri ve testleri listeler |
| `create_test` | Soruları ve kuralları kendi testin olarak kaydeder |
| `start_race`, `race_result` | Yarışı koşturur, puanları ve yanlış cevapları getirir |
| `compare_races` | Bir değişikliğin düzelttiği ve bozduğu cevapları listeler |
| `mark_answer` | Kural yanıldıysa puanı düzeltir |
| `ask_models` | Aynı soruyu birkaç modele sorar |

İki hazır prompt da geliyor: **Test my system prompt** ve **Which model should I use?**.

Asistan sorularını, cevapları, system prompt'unu ve modellerinin adlarını görür. API anahtarı döndüren bir aracı yok. Yarışların ücreti, uygulamadan başlattıkların gibi senin provider hesabına yazılır.

## Terminal

```
uv run parkur list
uv run parkur race -m deepseek-v4.1-flash -t guardrail --prompt prompt.md -o rapor.html
```

Bu örnekler kaynak koddan çalıştırmak için. İndirdiğin uygulamada `uv run parkur` yerine Mac'te `/Applications/Parkur.app/Contents/MacOS/Parkur`, Windows'ta `parkur-mcp.exe`, Linux'ta `./Parkur/Parkur` yaz.

`-m` ve `-t` birden fazla yazılabilir. Model için kadrodaki adı ya da `openrouter:google/gemma-4-31b-it` gibi `provider:model` biçimini kullan. Test için `parkur list` çıktısındaki adı ya da **Dosyaya aktar** ile kaydettiğin dosyayı ver. Rapor `.html`, `.csv`, `.md` ya da `.json` olabilir.

## Her prompt değişikliğini GitHub'da sına

`prompt.md` dosyanı ve test dosyanı kendi reponda tut. `--min 90` yazarsan bir model yüzde 90'ın altında kaldığında iş başarısız olur.

Colab modellerini adil karşılaştırmak için `--same` ekle. Bu yarışta her Colab modeli düz few-shot prompt ile koşar ve temperature herkes için 0 olur. API modelleri yine kendi chat template'iyle koşar, Parkur bunu sonuçta ayrıca yazar. Bazı modeller temperature kabul etmez ve provider'ın varsayılanıyla cevap verir, sonuçta bu da görünür. Asistandan başlatılan yarışta aynı ayar `start_race` aracının `same` parametresidir.

```yaml
name: Prompt
on:
  pull_request:
    paths: [prompt.md, magaza-testi.json]
jobs:
  race:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uvx --from git+https://github.com/mstfbiccer/parkur parkur race -m openai:MODEL -t magaza-testi.json --prompt prompt.md --min 90 -o rapor.html
        env:
          PARKUR_KEY_OPENAI: ${{ secrets.OPENAI_API_KEY }}
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: rapor
          path: rapor.html
```

Anahtar, `PARKUR_KEY_` ile başlayıp provider adının büyük harfleriyle biten ortam değişkeninden okunur. Çıkış kodu bütün modeller geçerse 0, puan düşük kalırsa 1, cevap alınamazsa ya da komut hatalıysa 2 olur. GitHub, fork'lardan gelen pull request'lere secret vermez. Onlar için yarışı repo sahibinin başlatması gerekir.

Modeller aynı soruya her seferinde aynı cevabı vermeyebilir, `--min` değerinde biraz pay bırak.

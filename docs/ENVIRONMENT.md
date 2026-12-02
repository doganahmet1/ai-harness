# Sunucu ortamı (genel özet)

> Repo açık olduğu için host adı, kullanıcı, IP ve diğer servislerin ayrıntıları burada tutulmaz.
> Ayrıntılı envanter Spark'ta `make env` ile alınır (çıktı repo'ya eklenmez).

| | |
|---|---|
| Donanım | NVIDIA DGX Spark (GB10), **aarch64**, CUDA 13 |
| Bellek | 121 GiB birleşik bellek, paylaşımlı; gözlemde ~47 GiB boş ve swap kullanımda → bellek baskısı var |
| Disk | yeterli (TB seviyesinde boş) |
| Docker | kullanılabilir |
| İnternet | var |

## Paylaşımlı servisler (DOKUNMA)
- Sunucuda başka ekiplerin **production** container'ları ve model servisleri (Ollama, vLLM) çalışıyor.
- Ollama'da 27B'lik bir Qwen modeli yüklü; v0 bunu kullanır, yeni model yüklenmez.

## Bu projeye ayrılan
- Dizin: `~/ai-harness`
- API portu: **8790**, sadece `127.0.0.1`

## Açık sorular
- Ollama'nın host'tan adresi (`localhost:11434`?) → `make check` ile doğrulanacak

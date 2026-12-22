# CineTrack listeleri

[TV listesini aç](https://raw.githubusercontent.com/memet1968konya/yayinlar/main/cinetrack/liste/tv.m3u) · [Son durum](liste/durum.json) · [Güncelle](https://github.com/memet1968konya/yayinlar/actions/workflows/cinetrack.yml)

Python 3 ile `python3 cinetrack/topla.py` çalıştırılır. GitHub görevi altı saatte bir planlandı. Kaynak arızasında TV bağlantı sayısı %20’den fazla düşerse önceki TV dosyası korunur. Alternatif adresler ayrı satırlardır. Adreslerin çalışması ve bölge erişimi kontrol edilmez. Kişisel anahtar ya da oturum bilgisi eklemeyin.

CineTrack 1.2.92 içindeki sağlayıcı kayıtları kaynak.json dosyasında. 49 film ve 58 dizi sağlayıcısı toplam 62 farklı sağlayıcıya karşılık gelir. RecTV+ burada film ve dizi için işaretli. Uygulama içindeki sağlayıcı kodları çalıştırılmaz.

Film başlangıç kataloğu SineBil bölümünün 400 filmidir. Cinemeta popüler film ve dizileri ekler. Bunlar izlenebilirlik garantisi vermez. Her turda tür başına en fazla 60 başlık sırayla CineTrack katalog API’sinde aranır. TMDB kimliği bilinen filmlerde Nuvio API de denenir. Dizi bölümleri Cinemeta sırasına göre her turda dizi başına bir bölüm ilerler. Başlık eşleşmeleri hatalı olabilir. 401, 403 veya 429 yanıtında ilgili tarama durur. Sorgu parametresi taşımayan doğrudan medya adresleri bulunursa film.m3u ve dizi.m3u üretilir. Bu yöntem tüm sitelerin arşivlerini taramaz.

İlk yerel denemede 7 GitHub listesi kullanıldı. Diğer ağ kaynakları GitHub çalıştırmasına bağlıdır. Sıfır değerleri sağlayıcının boş olduğunun kanıtı değildir.

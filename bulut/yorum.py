"""Yorumlar: yeni yorumları toplar, cevap taslağı yazar, onaylanan cevapları gönderir.

veri/yorumlar.json: {yorum_id: {hesap, medya_id, medya_ozet, link, kullanici, metin, zaman,
                                taslak, durum: bekliyor|onayli|gonderildi|yoksay|hata, cevap_id}}
Hesapta "otomatik_cevap" açıksa taslak beklemeden gönderilir.
"""
from instagram import IgHata, Instagram
from llm import Llm
from paylas import ig_id
from ortak import VERI, ayar, hesaplar, oku, ozet_yaz, simdi, token, yaz, zaman_oku

DOSYA = VERI / "yorumlar.json"

SISTEM = """Bir Instagram hesabının yöneticisisin. Takipçi yorumlarına kısa (1-2 cümle), sıcak, doğal Türkçe cevaplar yazarsın.
Bilmediğin bilgiyi (fiyat, adres, saat vb.) uydurmazsın; hesap bilgilerinde yoksa DM'den yazmalarını rica edersin.
Hakaret/spam yorumlara "cevap": "" verirsin. Sadece JSON verirsin."""


def taslak_yaz(llm, hesap, yeni):
    satirlar = "\n".join(f'{i}. [{y["medya_ozet"][:80]}] @{y["kullanici"]}: {y["metin"]}' for i, y in enumerate(yeni))
    istem = (f"Hesap: {hesap.get('kullanici') or hesap['ad']}\nKonu: {hesap.get('konu', '')}\n"
             f"Ses tonu: {hesap.get('ton', 'samimi')}\nHesap bilgileri: {hesap.get('bilgiler', '(yok)')}\n\n"
             f"Yorumlar ([gönderi özeti] @kullanıcı: yorum):\n{satirlar}\n\n"
             'Cevap biçimi: {"cevaplar": [{"no": 0, "cevap": "..."}, ...]} — her yorum için bir öğe.')
    d = llm.json_sor(SISTEM, istem, 0.6)
    return {int(c.get("no", -1)): str(c.get("cevap", "")).strip() for c in d.get("cevaplar", [])}


def topla(ig, hesap, kayit, ig_id):
    kullanici = (hesap.get("kullanici") or "").lstrip("@").lower()
    yeni = []
    for m in ig.son_medyalar(ig_id, int(hesap.get("yorum_medya", 10))):
        if not m.get("comments_count"):
            continue
        for y in ig.yorumlar(m["id"]):
            if y["id"] in kayit or (y.get("username") or "").lower() == kullanici:
                continue
            cevaplanmis = any((r.get("username") or "").lower() == kullanici
                              for r in (y.get("replies") or {}).get("data", []))
            kayit[y["id"]] = {"hesap": hesap["ad"], "medya_id": m["id"], "medya_ozet": (m.get("caption") or "")[:120],
                              "link": m.get("permalink", ""), "kullanici": y.get("username", ""),
                              "metin": y.get("text", ""), "zaman": y.get("timestamp", ""), "taslak": "",
                              "durum": "gonderildi" if cevaplanmis else "bekliyor"}
            if not cevaplanmis:
                yeni.append(y["id"])
    return yeni


def temizle(kayit, gun=30):
    sinir = simdi().timestamp() - gun * 86400
    for k in [k for k, y in kayit.items() if y["durum"] in ("gonderildi", "yoksay")]:
        z = zaman_oku((kayit[k].get("zaman") or "").replace("+0000", "+00:00"))
        if z and z.timestamp() < sinir:
            del kayit[k]


def main(istek=None, llm=None):
    kayit = oku(DOSYA, {}) or {}
    surum = ayar()["ig_surum"]
    toplam_yeni = gonderilen = 0
    for h in hesaplar():
        tok = token(h)
        if not tok:
            continue
        ig = Instagram(tok, surum, istek)
        try:
            yeni = topla(ig, h, kayit, ig_id(ig, h))
        except IgHata as e:
            ozet_yaz(f"{h['ad']}: yorumlar okunamadı — {e}")
            continue
        if yeni:
            llm = llm or Llm()
            yorumlar = [kayit[k] for k in yeni]
            for i, cevap in taslak_yaz(llm, h, yorumlar).items():
                if 0 <= i < len(yeni):
                    kayit[yeni[i]]["taslak"] = cevap
                    if not cevap:
                        kayit[yeni[i]]["durum"] = "yoksay"
                    elif h.get("otomatik_cevap"):
                        kayit[yeni[i]]["durum"] = "onayli"
            toplam_yeni += len(yeni)
        for yid, y in kayit.items():
            if y["hesap"] != h["ad"] or y["durum"] != "onayli" or not y.get("taslak"):
                continue
            try:
                y["cevap_id"] = ig.cevapla(yid, y["taslak"])
                y["durum"] = "gonderildi"
                gonderilen += 1
            except IgHata as e:
                y["durum"], y["hata"] = "hata", str(e)
    temizle(kayit)
    yaz(DOSYA, kayit)
    ozet_yaz(f"{toplam_yeni} yeni yorum, {gonderilen} cevap gönderildi.")


if __name__ == "__main__":
    main()

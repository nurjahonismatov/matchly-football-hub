# MATCHLY — kompyuteringizda ishga tushirish

## Sizdan kerak bo‘ladigan ma’lumotlar

- Telegram’dagi @BotFather bergan bot tokeni.
- API-Football hisobingizdagi API-Sports kaliti.
- O‘zingizning raqamli Telegram ID’ingiz (administrator uchun).
- PostgreSQL uchun yangi kuchli parol.

Kalitlarni chatga yubormang. Ularni faqat kompyuteringizdagi `.env` faylida saqlang.
`.env.example` dagi qiymatlar namuna, haqiqiy kalitlar emas.

## 1. Tayyorlash

Docker Desktop’ni o‘rnating va ishga tushiring. Linux’da Docker Engine va Compose
kerak. Arxivni oching, terminalda `matchly` papkasiga kiring.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

Linux/macOS:

```bash
cp .env.example .env
chmod 600 .env
```

`.env` ichida `BOT_TOKEN`, `API_FOOTBALL_KEY`, `POSTGRES_PASSWORD`, `ADMIN_IDS`
qiymatlarini o‘zingiznikiga almashtiring. `DEFAULT_LANGUAGE=uz` qo‘ysangiz,
yangi foydalanuvchilar uchun boshlang‘ich til o‘zbekcha bo‘ladi.
`DEFAULT_TIMEZONE=Asia/Tashkent` bo‘lib qolishi mumkin.

Compose parolni ulanish manziliga ham qo‘yadi: parol uchun kamida 24 belgili
tasodifiy harf-raqamlar ketma-ketligini ishlating; `@`, `:`, `/`, `%`, `$`
kabi belgilarni bu sodda sozlamada ishlatmang.
Docker konteynerida `DATABASE_URL` va `REDIS_URL` avtomatik sozlanadi.

## 2. Ishga tushirish

```bash
docker compose up --build -d
docker compose logs -f bot
```

Log kuzatishni Ctrl+C bilan to‘xtatish botni o‘chirmaydi.
Botni to‘xtatish: `docker compose down`. `-v` qo‘shmang — saqlangan ma’lumotlarni o‘chiradi.

## 3. Ulanishlarni tekshirish

```bash
docker compose exec bot python verify.py
```

Tekshiruv Telegram tokenini, API-Football’ni, PostgreSQL migratsiyasini va Redis’ni
tekshiradi. API-Football hisobidan bitta so‘rov sarflanadi. Maxfiy qiymatlar
chiqarilmaydi va Telegram xabarlari yuborilmaydi. `XATO` chiqsa, tegishli kalit,
internet va xizmat sozlamalarini tekshiring. Boshqa bot nusxasini bir vaqtda ishlatmang.

## 4. Telegram’da haqiqiy sinov

1. Botingizni ochib `/start` yuboring.
2. O‘zbek, ingliz va rus tillarini tanlab menyularni tekshiring.
3. Bugungi o‘yinlarni oching. API rejangiz ma’lumot bermasa, bot uni o‘ylab topmaydi.
4. Klubni qidirib sevimlilarga qo‘shing.
5. O‘yin boshlanishidan oldin ovoz bering va ovozingizni almashtirib ko‘ring.
6. Haqiqiy yaqinlashayotgan o‘yin uchun eslatmani, keyin yakuniy hisob xabarini tekshiring.
7. `ADMIN_IDS` ga kiritilgan hisobdan `/admin` ni tekshiring.

Kompyuteringiz yoqilgan va internetga ulangan bo‘lishi shart. Uyqu rejimi yoki
o‘chirish bot va eslatmalarni to‘xtatadi. Veb-sahifani e’lon qilish Telegram botini
ishga tushirmaydi; vebdagi Telegram namoyishi haqiqiy bot sozlamalarini saqlamaydi.

## Ushbu topshirishda tekshirilganlar

- 30 ta Python testi o‘tdi: modullar yuklanishi, API xatolari va keshi, tillar,
  vaqt mintaqasi, ovoz berish, xabarnomalar va xavfsiz diagnostika.
- Veb-test o‘tdi; sahifalar va asosiy tugmalar kompyuter va telefon ekranlarida tekshirildi.
- Haqiqiy Telegram, API-Football va PostgreSQL ulanishlari sizning kalitlaringiz
  va ishlayotgan kompyuteringizni kutmoqda; ular hali tasdiqlanmagan.

To‘liq texnik qo‘llanma: `README.md`.
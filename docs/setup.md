# ব্যাকএন্ড চালানোর নিয়ম

শুধু এই ডকুমেন্ট দেখে নতুন একটা কম্পিউটার বা সার্ভারে পুরো ব্যাকএন্ড চালু করা যাবে।

## ১. যা লাগবে

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, Mac) বা Docker Engine (Linux সার্ভার)
- এই প্রজেক্টের কোড

Python বা PostgreSQL আলাদা করে ইনস্টল করতে হবে না। নিচের সব কমান্ড `Project_Backend` ফোল্ডার থেকে চালাতে হবে।

## ২. `.env` ফাইল তৈরি

`.env.example` ফাইলটা কপি করে নাম দিন `.env`, তারপর এগুলো পূরণ করুন:

| নাম | কী বসাতে হবে |
|---|---|
| `POSTGRES_PASSWORD` | নিজের বানানো পাসওয়ার্ড, শুধু ইংরেজি অক্ষর ও সংখ্যা |
| `JWT_SECRET_KEY` | নিচের কমান্ডে যে লম্বা লেখা আসবে সেটা |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | Gmail হলে `smtp.gmail.com`, ইমেইল ও অ্যাপ পাসওয়ার্ড। নিজের কম্পিউটারে তিনটাই খালি রাখা যায়, তখন OTP লগে দেখা যাবে |
| `OPENAI_API_KEY` | OpenAI-এর key। খালি রাখলে শুধু AI বন্ধ থাকবে, বাকি সব চলবে |

```bash
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_hex(32))"
```

`.env` কখনো Git-এ দেওয়া বা কাউকে পাঠানো যাবে না।

## ৩. নিজের কম্পিউটারে চালানো

| কাজ | কমান্ড |
|---|---|
| চালু করা | `docker compose --env-file .env -f docker/docker-compose.yml up -d --build` |
| ডেটাবেসের টেবিল তৈরি বা আপডেট | `docker compose --env-file .env -f docker/docker-compose.yml exec api alembic upgrade head` |
| প্রথম অ্যাডমিন তৈরি | `docker compose --env-file .env -f docker/docker-compose.yml exec api python -m app.create_admin` |
| সব টেস্ট চালানো | `docker compose --env-file .env -f docker/docker-compose.yml exec api python -m pytest -q` |
| লগ দেখা | `docker compose --env-file .env -f docker/docker-compose.yml logs -f api` |
| বন্ধ করা | `docker compose --env-file .env -f docker/docker-compose.yml down` |

- চালু হলে `http://localhost:8000/docs`-এ সব API দেখা যাবে।
- কোড বদলালে অ্যাপ নিজে থেকে নতুন কোড নেয়। `requirements.txt` বদলালে আবার `up -d --build` দিতে হবে।
- `.env` বদলালে `up -d --force-recreate api` দিতে হবে।
- `down`-এর সাথে `-v` দেওয়া যাবে না, দিলে সব ডেটা মুছে যাবে।

## ৪. সার্ভারে চালানো

সার্ভারের জন্য আলাদা ফাইল: `docker/docker-compose.prod.yml`।

| বিষয় | নিজের কম্পিউটার | সার্ভার |
|---|---|---|
| কোড | ফোল্ডার থেকে সরাসরি, বদলালেই নতুন কোড | ইমেজের ভেতরে |
| ডেটাবেসের টেবিল | হাতে কমান্ড দিয়ে | চালু হওয়ার সময় নিজে থেকেই |
| ডেটাবেসে বাইরে থেকে ঢোকা | `5434` পোর্টে | যায় না |
| আপলোড করা ফাইল | `uploads/` ফোল্ডার | `uploads` নামের Docker volume |
| সার্ভার রিস্টার্ট হলে | হাতে চালু করতে হয় | নিজে থেকেই চালু হয় |

### `.env`-এ যা আলাদা হবে

- `CORS_ORIGINS`-এ শুধু আসল ওয়েবসাইটের ঠিকানা, যেমন `["https://example.com"]`। `https://` না হলে অ্যাপ চালু হবে না।
- `SMTP_*` তিনটাই লাগবে, না হলে অ্যাপ চালু হবে না।
- `JWT_SECRET_KEY`, `POSTGRES_PASSWORD` ও `OPENAI_API_KEY` নিজের কম্পিউটারেরগুলো থেকে আলাদা হবে।

### কমান্ড

বারবার লম্বা কমান্ড না লিখতে আগে একবার:

```bash
alias dc="docker compose --env-file .env -f docker/docker-compose.prod.yml"
```

| কাজ | কমান্ড |
|---|---|
| প্রথমবার চালু করা, বা নতুন কোড আসার পর আপডেট | `dc up -d --build` |
| প্রথম অ্যাডমিন তৈরি | `dc exec api python -m app.create_admin` |
| ঠিকমতো চলছে কি না দেখা | `dc ps` ও `curl http://localhost:8000/health` |
| লগ দেখা | `dc logs -f api` |

### সামনে যা বসাতে হবে

অ্যাপ সার্ভারের ভেতরে `127.0.0.1:8000`-এ চলে, বাইরে থেকে সরাসরি ঢোকা যায় না। সামনে Nginx বা Caddy লাগবে, সেখানে:

- HTTPS থাকতে হবে।
- একটা রিকোয়েস্টের সর্বোচ্চ সাইজ ১০ MB রাখতে হবে (Nginx-এ `client_max_body_size 10m;`)।
- অপেক্ষার সময় অন্তত ৯০ সেকেন্ড রাখতে হবে (Nginx-এ `proxy_read_timeout 90s;`), কারণ AI-এর উত্তরে সময় লাগে।

### মনে রাখার বিষয়

- অ্যাপ একটা প্রসেসেই চালাতে হবে, `--workers` দেওয়া যাবে না। চলতে থাকা AI-এর কাজগুলো অ্যাপের মেমোরিতে থাকে।
- আপডেট করার সময় চলতে থাকা AI-এর কাজ বাতিল হয়। স্টুডেন্টকে আবার চেষ্টা করতে হবে।

## ৫. ব্যাকআপ নেওয়া ও ফিরিয়ে আনা

ডেটাবেস ও আপলোড করা ফাইল, দুটোরই ব্যাকআপ লাগবে। এগুলো Linux বা Git Bash-এ চালাতে হবে, PowerShell-এ ফাইল নষ্ট হয়ে যায়।

**ব্যাকআপ:**

```bash
mkdir -p ~/backup
dc exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > ~/backup/db.dump
dc exec -T api tar -czf - uploads > ~/backup/uploads.tar.gz
```

**ফিরিয়ে আনা** (এখনকার ডেটার জায়গায় ব্যাকআপের ডেটা বসবে):

```bash
dc stop api
dc exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < ~/backup/db.dump
dc start api
dc exec -T api tar -xzf - < ~/backup/uploads.tar.gz
```

- ব্যাকআপ রোজ নেওয়া ভালো, আর সার্ভারের বাইরে অন্য জায়গায়ও রাখতে হবে।
- ব্যাকআপে স্টুডেন্টদের ব্যক্তিগত তথ্য থাকে, তাই নিরাপদ জায়গায় রাখতে হবে।

## ৬. কত জন একসাথে ব্যবহার করতে পারে

২৭ ডিসেম্বর ২০২৬-এ একটা সাধারণ ল্যাপটপে মাপা, পরীক্ষার প্রোগ্রামও একই ল্যাপটপে চলছিল:

| পরীক্ষা | ফল |
|---|---|
| ১০০ জন, প্রতি সেকেন্ডে একটা করে ক্লিক | কোনোটা ব্যর্থ হয়নি, সাধারণত ০.৯ সেকেন্ডে উত্তর |
| ৩০০ জন, প্রতি ৫ সেকেন্ডে একটা করে ক্লিক | কোনোটা ব্যর্থ হয়নি, সাধারণত ১.৭ সেকেন্ডে উত্তর |
| ৮০টা AI চ্যাট একসাথে | কোনোটা ব্যর্থ হয়নি |

## ৭. প্যাকেজের নিরাপত্তা দেখা

মাসে একবার চালানো ভালো:

```bash
docker compose --env-file .env -f docker/docker-compose.yml run --rm --no-deps api sh -c "pip install -q pip-audit && python -m pip_audit -r requirements.txt"
```

২৭ ডিসেম্বর ২০২৬-এ একটা সমস্যা পাওয়া গেছে: `pillow 13.0.0`, CVE-2026-137940। সমস্যাটা `ImageMath` অংশে, আমাদের অ্যাপ সেটা ব্যবহার করে না, তাই ঝুঁকি নেই। ঠিক করা সংস্করণ তখনো বের হয়নি। `pillow` আসে `fpdf2`-এর সাথে, নতুন সংস্করণ এলে `up -d --build` দিলেই আসবে।

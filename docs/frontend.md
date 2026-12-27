# ফ্রন্টএন্ডের জন্য API-এর নিয়ম

সব API, পাঠানোর তথ্য ও উত্তরের ফরম্যাট দেখা যাবে `http://localhost:8000/docs`-এ। এখানে শুধু সেই নিয়মগুলো আছে, যেগুলো সেখানে দেখে বোঝা যায় না।

সব ঠিকানার শুরুতে `/api/v1` থাকবে।

## সাইন ইন

1. `POST /auth/login` দুটো টোকেন দেয়: `access_token` (১৫ মিনিট) ও `refresh_token` (৭ দিন)।
2. প্রতিটা রিকোয়েস্টে হেডার দিতে হবে: `Authorization: Bearer <access_token>`।
3. `401` এলে `POST /auth/refresh` দিয়ে নতুন `access_token` নিয়ে আবার চেষ্টা করতে হবে। সেখানেও `401` এলে লগইন পেজে পাঠাতে হবে।
4. নতুন OTP চাওয়ার মাঝে ১ মিনিট অপেক্ষা করতে হবে।

## এরর

সব এররের ফরম্যাট এক:

```json
{ "message": "Some of the information is not valid", "errors": [{ "field": "email", "message": "..." }] }
```

`message` সরাসরি ইউজারকে দেখানো যাবে। `errors` শুধু ফর্মের ভুলের সময় থাকে।

| কোড | মানে |
|---|---|
| `401` | সাইন ইন করা নেই |
| `403` | এই রোল বা মেনুর অনুমতি নেই |
| `404` | নেই, বা অন্য কারও |
| `409` | এখন করা যাবে না, যেমন আগে থেকেই আছে |
| `422` | পাঠানো তথ্যে ভুল |
| `429` | আজকের সীমা শেষ, বা বারবার ভুল পাসওয়ার্ড |
| `503` | AI এখন ব্যস্ত বা বন্ধ |

## মেনু

`GET /me/menus` যে মেনুগুলো দেয়, শুধু সেগুলো দেখাতে হবে। অ্যাডমিন মেনু বন্ধ করলে তার API-ও `403` দেয়।

## AI মেন্টর চ্যাট

`POST /ai/chats/{chat_id}/messages`-এর উত্তর টুকরো টুকরো আসে (server-sent events)। `EventSource` দিয়ে হবে না, কারণ সেটা `POST` ও হেডার পাঠাতে পারে না। `fetch` দিয়ে পড়তে হবে:

```ts
const response = await fetch(url, { method: 'POST', headers, body: JSON.stringify({ content }) });
if (!response.ok) throw new Error((await response.json()).message);

const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
let rest = '';
while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    const blocks = (rest + value).split('\n\n');
    rest = blocks.pop()!; // হয়তো এখনো পুরোটা আসেনি
    for (const block of blocks) {
        const [name, data] = block.split('\n');
        handle(name.slice(7), JSON.parse(data.slice(6)));
    }
}
```

| ইভেন্ট | কী থাকে |
|---|---|
| `question` | সেভ হওয়া প্রশ্ন |
| `delta` | `text`: উত্তরের পরের টুকরো |
| `answer` | সেভ হওয়া পুরো উত্তর, এটাই শেষ |
| `error` | `message`: উত্তর আসেনি, প্রশ্নও সেভ হয়নি |

`answer` বা `error` ছাড়াই থেমে গেলে সংযোগ কেটে গেছে, আবার চেষ্টা করতে বলতে হবে।

## AI-এর বাকি কাজ

স্টাডি প্ল্যান, ইমপ্রুভমেন্ট প্ল্যান, ক্যারিয়ার, রিজুমের স্কোর ও ইন্টারভিউ ব্যাকগ্রাউন্ডে চলে:

1. `POST` করলে `202` ও একটা কাজের `id` আসে।
2. `status` `running` থাকলে ২ সেকেন্ড পরপর `GET /ai/jobs/{id}` দিয়ে দেখতে হবে।
3. `completed` হলে `result_id` দিয়ে ফলাফল আনতে হবে।
4. `failed` হলে `error` দেখিয়ে আবার চেষ্টার বাটন দিতে হবে।
5. `404` এলে সার্ভার রিস্টার্ট হয়েছে, আবার শুরু করতে হবে।

মক ইন্টারভিউতে যে প্রশ্নের `answer` খালি, সেটাই পরের প্রশ্ন।

## AI ব্যবহারের আগে জানানো

- প্রথমবার AI ব্যবহারের আগে জানাতে হবে যে স্টুডেন্টের তথ্য OpenAI-তে যায়।
- প্রতিটা ফলাফলের নিচে লিখতে হবে: "AI ভুল করতে পারে, গুরুত্বপূর্ণ সিদ্ধান্তের আগে যাচাই করুন"।

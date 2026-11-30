"""Reply templates. Replies are filled from ledger numbers, never from model text.

'hi' is Devanagari Hindi; 'hi-Latn' is romanised Hinglish for typed/romanised input.
"""
from __future__ import annotations

import re

LANGS = {
    "hi": "हिन्दी", "ta": "தமிழ்", "te": "తెలుగు", "bn": "বাংলা", "mr": "मराठी", "gu": "ગુજરાતી", "kn": "ಕನ್ನಡ",
}

T: dict[str, dict[str, str]] = {
    "hi-Latn": {
        "bill_udhaar": "{party}, {amount} rupaye udhaar. Theek hai?",
        "bill_party": "{party}, {amount} rupaye. Theek hai?",
        "bill": "Kul {amount} rupaye. Theek hai?",
        "saved": "Bill save ho gaya.",
        "repeat": "Dobara boliye.",
        "suggest_type": "Samajh nahi aaya ji, type kar dijiye.",
        "which": "Kaun se {q}?",
        "not_found": "{q} nahi mila ji.",
        "day": "Aaj ki bikri {amount} rupaye, {n} bill.",
        "low": "{n} cheezein khatam hone wali hain.",
        "stock_ok": "Sab cheezein poori hain ji.",
        "top": "Sabse zyada {name} bika, {qty}.",
        "top_none": "Abhi koi bikri nahi hui ji.",
        "oos": "Maaf kijiye ji, yeh main abhi nahi kar sakta.",
        "payment": "{party} se {amount} rupaye mile. Theek hai?",
        "payment_out": "{party} ko {amount} rupaye diye. Theek hai?",
        "payment_saved": "Payment save ho gaya.",
        "purchase": "{party} ka maal, {amount} rupaye. Stock mein jodun?",
        "purchase_saved": "Stock jud gaya.",
        "undo": "Pichhli entry {amount} rupaye hatani hai? PIN daaliye.",
        "undone": "Wapas le liya gaya.",
        "nothing_undo": "Hatane ke liye kuch nahi hai ji.",
        "cancelled": "Theek hai ji, radd kar diya.",
        "near_expiry": "{n} batch jaldi expire honge.",
        "near_expiry_none": "Koi dawai jaldi expire nahi ho rahi ji.",
        "subs": "{name} ki jagah {n} dawaiyan hain.",
        "stock_of": "{name} ka stock {qty} hai.",
        "khata": "{party} ka khata {amount} rupaye.",
        "error": "Kuch gadbad hui ji, dobara koshish kijiye.",
        "edit": "Boliye ji, kya badalna hai?",
        "pin": "Iske liye maalik ka PIN chahiye.",
        "role": "Yeh sirf maalik dekh sakte hain ji.",
        "reminders": "{n} logon ko yaad dilana hai. PIN daaliye.",
        "reminders_ready": "Reminder taiyaar hain.",
    },
    "hi": {
        "bill_udhaar": "{party}, {amount} रुपये उधार। ठीक है?",
        "bill_party": "{party}, {amount} रुपये। ठीक है?",
        "bill": "कुल {amount} रुपये। ठीक है?",
        "saved": "बिल सेव हो गया।",
        "repeat": "दोबारा बोलिए।",
        "suggest_type": "समझ नहीं आया जी, टाइप कर दीजिए।",
        "which": "कौन से {q}?",
        "not_found": "{q} नहीं मिला जी।",
        "day": "आज की बिक्री {amount} रुपये, {n} बिल।",
        "low": "{n} चीज़ें खत्म होने वाली हैं।",
        "stock_ok": "सब चीज़ें पूरी हैं जी।",
        "top": "सबसे ज़्यादा {name} बिका, {qty}।",
        "top_none": "अभी कोई बिक्री नहीं हुई जी।",
        "oos": "माफ़ कीजिए जी, यह मैं अभी नहीं कर सकता।",
        "payment": "{party} से {amount} रुपये मिले। ठीक है?",
        "payment_out": "{party} को {amount} रुपये दिए। ठीक है?",
        "payment_saved": "पेमेंट सेव हो गया।",
        "purchase": "{party} का माल, {amount} रुपये। स्टॉक में जोड़ूँ?",
        "purchase_saved": "स्टॉक जुड़ गया।",
        "undo": "पिछली एंट्री {amount} रुपये हटानी है? PIN डालिए।",
        "undone": "वापस ले लिया गया।",
        "nothing_undo": "हटाने के लिए कुछ नहीं है जी।",
        "cancelled": "ठीक है जी, रद्द कर दिया।",
        "near_expiry": "{n} बैच जल्दी एक्सपायर होंगे।",
        "near_expiry_none": "कोई दवाई जल्दी एक्सपायर नहीं हो रही जी।",
        "subs": "{name} की जगह {n} दवाइयाँ हैं।",
        "stock_of": "{name} का स्टॉक {qty} है।",
        "khata": "{party} का खाता {amount} रुपये।",
        "error": "कुछ गड़बड़ हुई जी, दोबारा कोशिश कीजिए।",
        "edit": "बोलिए जी, क्या बदलना है?",
        "pin": "इसके लिए मालिक का PIN चाहिए।",
        "role": "यह सिर्फ़ मालिक देख सकते हैं जी।",
        "reminders": "{n} लोगों को याद दिलाना है। PIN डालिए।",
        "reminders_ready": "रिमाइंडर तैयार हैं।",
    },
    "ta": {
        "bill_udhaar": "{party}, {amount} ரூபாய் கடன். சரியா?",
        "bill_party": "{party}, {amount} ரூபாய். சரியா?",
        "bill": "மொத்தம் {amount} ரூபாய். சரியா?",
        "saved": "பில் சேமிக்கப்பட்டது.",
        "repeat": "மீண்டும் சொல்லுங்கள்.",
        "suggest_type": "புரியவில்லை, தயவுசெய்து டைப் செய்யுங்கள்.",
        "which": "எந்த {q}?",
        "not_found": "{q} கிடைக்கவில்லை.",
        "day": "இன்று விற்பனை {amount} ரூபாய், {n} பில்.",
        "low": "{n} பொருட்கள் தீரப்போகின்றன.",
        "stock_ok": "எல்லா பொருட்களும் போதுமான அளவில் உள்ளன.",
        "top": "அதிகம் விற்றது {name}, {qty}.",
        "top_none": "இன்னும் விற்பனை இல்லை.",
        "oos": "மன்னிக்கவும், இதை இப்போது செய்ய முடியாது.",
        "payment": "{party} இடமிருந்து {amount} ரூபாய் வரவு. சரியா?",
        "payment_out": "{party} க்கு {amount} ரூபாய் கொடுத்தது. சரியா?",
        "payment_saved": "வரவு சேமிக்கப்பட்டது.",
        "purchase": "{party} சரக்கு, {amount} ரூபாய். ஸ்டாக்கில் சேர்க்கவா?",
        "purchase_saved": "ஸ்டாக் சேர்க்கப்பட்டது.",
        "undo": "கடைசி பதிவு {amount} ரூபாய் நீக்கவா? PIN போடுங்கள்.",
        "undone": "திரும்பப் பெறப்பட்டது.",
        "nothing_undo": "நீக்க எதுவும் இல்லை.",
        "cancelled": "சரி, ரத்து செய்தேன்.",
        "near_expiry": "{n} பேட்ச் விரைவில் காலாவதியாகும்.",
        "near_expiry_none": "விரைவில் காலாவதியாகும் மருந்து இல்லை.",
        "subs": "{name} க்கு {n} மாற்று மருந்துகள் உள்ளன.",
        "stock_of": "{name} ஸ்டாக் {qty}.",
        "khata": "{party} கணக்கு {amount} ரூபாய்.",
        "error": "ஏதோ தவறு, மீண்டும் முயற்சிக்கவும்.",
        "edit": "சொல்லுங்கள், என்ன மாற்ற வேண்டும்?",
        "pin": "இதற்கு உரிமையாளர் PIN தேவை.",
        "role": "இதை உரிமையாளர் மட்டுமே பார்க்க முடியும்.",
        "reminders": "{n} பேருக்கு நினைவூட்ட வேண்டும். PIN போடுங்கள்.",
        "reminders_ready": "நினைவூட்டல்கள் தயார்.",
    },
    "te": {
        "bill_udhaar": "{party}, {amount} రూపాయలు అప్పు. సరేనా?",
        "bill_party": "{party}, {amount} రూపాయలు. సరేనా?",
        "bill": "మొత్తం {amount} రూపాయలు. సరేనా?",
        "saved": "బిల్ సేవ్ అయింది.",
        "repeat": "మళ్ళీ చెప్పండి.",
        "suggest_type": "అర్థం కాలేదు, దయచేసి టైప్ చేయండి.",
        "which": "ఏ {q}?",
        "not_found": "{q} దొరకలేదు.",
        "day": "ఈరోజు అమ్మకాలు {amount} రూపాయలు, {n} బిల్లులు.",
        "low": "{n} వస్తువులు అయిపోతున్నాయి.",
        "stock_ok": "అన్ని వస్తువులు సరిపడా ఉన్నాయి.",
        "top": "ఎక్కువగా అమ్ముడైనది {name}, {qty}.",
        "top_none": "ఇంకా అమ్మకాలు లేవు.",
        "oos": "క్షమించండి, ఇది ఇప్పుడు చేయలేను.",
        "payment": "{party} నుండి {amount} రూపాయలు వచ్చాయి. సరేనా?",
        "payment_out": "{party} కి {amount} రూపాయలు ఇచ్చాము. సరేనా?",
        "payment_saved": "చెల్లింపు సేవ్ అయింది.",
        "purchase": "{party} సరుకు, {amount} రూపాయలు. స్టాక్‌లో చేర్చనా?",
        "purchase_saved": "స్టాక్ చేర్చబడింది.",
        "undo": "చివరి ఎంట్రీ {amount} రూపాయలు తీసేయనా? PIN ఇవ్వండి.",
        "undone": "వెనక్కి తీసుకున్నాను.",
        "nothing_undo": "తీసేయడానికి ఏమీ లేదు.",
        "cancelled": "సరే, రద్దు చేశాను.",
        "near_expiry": "{n} బ్యాచ్‌లు త్వరలో ఎక్స్‌పైర్ అవుతాయి.",
        "near_expiry_none": "త్వరలో ఎక్స్‌పైర్ అయ్యే మందులు లేవు.",
        "subs": "{name} కి {n} ప్రత్యామ్నాయాలు ఉన్నాయి.",
        "stock_of": "{name} స్టాక్ {qty}.",
        "khata": "{party} ఖాతా {amount} రూపాయలు.",
        "error": "ఏదో తప్పు జరిగింది, మళ్ళీ ప్రయత్నించండి.",
        "edit": "చెప్పండి, ఏం మార్చాలి?",
        "pin": "దీనికి యజమాని PIN కావాలి.",
        "role": "ఇది యజమాని మాత్రమే చూడగలరు.",
        "reminders": "{n} మందికి గుర్తు చేయాలి. PIN ఇవ్వండి.",
        "reminders_ready": "రిమైండర్లు సిద్ధం.",
    },
    "bn": {
        "bill_udhaar": "{party}, {amount} টাকা বাকি। ঠিক আছে?",
        "bill_party": "{party}, {amount} টাকা। ঠিক আছে?",
        "bill": "মোট {amount} টাকা। ঠিক আছে?",
        "saved": "বিল সেভ হয়েছে।",
        "repeat": "আবার বলুন।",
        "suggest_type": "বুঝতে পারিনি, দয়া করে টাইপ করুন।",
        "which": "কোন {q}?",
        "not_found": "{q} পাওয়া যায়নি।",
        "day": "আজকের বিক্রি {amount} টাকা, {n}টি বিল।",
        "low": "{n}টি জিনিস শেষ হয়ে আসছে।",
        "stock_ok": "সব জিনিস যথেষ্ট আছে।",
        "top": "সবচেয়ে বেশি বিক্রি {name}, {qty}।",
        "top_none": "এখনও কোনো বিক্রি হয়নি।",
        "oos": "দুঃখিত, এটা এখন করতে পারব না।",
        "payment": "{party} থেকে {amount} টাকা পেলাম। ঠিক আছে?",
        "payment_out": "{party}-কে {amount} টাকা দিলাম। ঠিক আছে?",
        "payment_saved": "পেমেন্ট সেভ হয়েছে।",
        "purchase": "{party}-এর মাল, {amount} টাকা। স্টকে যোগ করব?",
        "purchase_saved": "স্টকে যোগ হয়েছে।",
        "undo": "শেষ এন্ট্রি {amount} টাকা বাদ দেব? PIN দিন।",
        "undone": "ফেরত নেওয়া হয়েছে।",
        "nothing_undo": "বাদ দেওয়ার কিছু নেই।",
        "cancelled": "ঠিক আছে, বাতিল করলাম।",
        "near_expiry": "{n}টি ব্যাচের মেয়াদ শীঘ্রই শেষ হবে।",
        "near_expiry_none": "শীঘ্রই মেয়াদ শেষ হওয়ার ওষুধ নেই।",
        "subs": "{name}-এর {n}টি বিকল্প আছে।",
        "stock_of": "{name} স্টক {qty}।",
        "khata": "{party}-এর খাতা {amount} টাকা।",
        "error": "কিছু ভুল হয়েছে, আবার চেষ্টা করুন।",
        "edit": "বলুন, কী বদলাতে হবে?",
        "pin": "এর জন্য মালিকের PIN লাগবে।",
        "role": "এটা শুধু মালিক দেখতে পারেন।",
        "reminders": "{n} জনকে মনে করাতে হবে। PIN দিন।",
        "reminders_ready": "রিমাইন্ডার তৈরি।",
    },
    "mr": {
        "bill_udhaar": "{party}, {amount} रुपये उधारी. बरोबर आहे?",
        "bill_party": "{party}, {amount} रुपये. बरोबर आहे?",
        "bill": "एकूण {amount} रुपये. बरोबर आहे?",
        "saved": "बिल सेव्ह झाले.",
        "repeat": "पुन्हा सांगा.",
        "suggest_type": "समजले नाही, कृपया टाइप करा.",
        "which": "कोणते {q}?",
        "not_found": "{q} सापडले नाही.",
        "day": "आजची विक्री {amount} रुपये, {n} बिले.",
        "low": "{n} वस्तू संपत आल्या आहेत.",
        "stock_ok": "सर्व वस्तू पुरेशा आहेत.",
        "top": "सर्वात जास्त विकले {name}, {qty}.",
        "top_none": "अजून विक्री झाली नाही.",
        "oos": "माफ करा, हे आत्ता करू शकत नाही.",
        "payment": "{party} कडून {amount} रुपये मिळाले. बरोबर आहे?",
        "payment_out": "{party} ला {amount} रुपये दिले. बरोबर आहे?",
        "payment_saved": "पेमेंट सेव्ह झाले.",
        "purchase": "{party} चा माल, {amount} रुपये. स्टॉकमध्ये जोडू?",
        "purchase_saved": "स्टॉक जोडला.",
        "undo": "शेवटची नोंद {amount} रुपये काढू? PIN टाका.",
        "undone": "परत घेतले.",
        "nothing_undo": "काढण्यासारखे काही नाही.",
        "cancelled": "ठीक आहे, रद्द केले.",
        "near_expiry": "{n} बॅच लवकरच एक्सपायर होतील.",
        "near_expiry_none": "लवकर एक्सपायर होणारे औषध नाही.",
        "subs": "{name} ला {n} पर्याय आहेत.",
        "stock_of": "{name} स्टॉक {qty}.",
        "khata": "{party} चे खाते {amount} रुपये.",
        "error": "काहीतरी चुकले, पुन्हा प्रयत्न करा.",
        "edit": "सांगा, काय बदलायचे?",
        "pin": "यासाठी मालकाचा PIN लागेल.",
        "role": "हे फक्त मालक पाहू शकतात.",
        "reminders": "{n} लोकांना आठवण करायची आहे. PIN टाका.",
        "reminders_ready": "रिमाइंडर तयार आहेत.",
    },
    "gu": {
        "bill_udhaar": "{party}, {amount} રૂપિયા ઉધાર. બરાબર છે?",
        "bill_party": "{party}, {amount} રૂપિયા. બરાબર છે?",
        "bill": "કુલ {amount} રૂપિયા. બરાબર છે?",
        "saved": "બિલ સેવ થઈ ગયું.",
        "repeat": "ફરીથી બોલો.",
        "suggest_type": "સમજાયું નહીં, કૃપા કરીને ટાઇપ કરો.",
        "which": "કયા {q}?",
        "not_found": "{q} મળ્યું નહીં.",
        "day": "આજનું વેચાણ {amount} રૂપિયા, {n} બિલ.",
        "low": "{n} વસ્તુઓ ખૂટવાની છે.",
        "stock_ok": "બધી વસ્તુઓ પૂરતી છે.",
        "top": "સૌથી વધુ વેચાયું {name}, {qty}.",
        "top_none": "હજી કોઈ વેચાણ નથી.",
        "oos": "માફ કરશો, આ હમણાં નહીં થાય.",
        "payment": "{party} પાસેથી {amount} રૂપિયા મળ્યા. બરાબર છે?",
        "payment_out": "{party} ને {amount} રૂપિયા આપ્યા. બરાબર છે?",
        "payment_saved": "પેમેન્ટ સેવ થયું.",
        "purchase": "{party} નો માલ, {amount} રૂપિયા. સ્ટોકમાં ઉમેરું?",
        "purchase_saved": "સ્ટોક ઉમેરાયો.",
        "undo": "છેલ્લી એન્ટ્રી {amount} રૂપિયા કાઢી નાખું? PIN નાખો.",
        "undone": "પાછું લીધું.",
        "nothing_undo": "કાઢવા જેવું કંઈ નથી.",
        "cancelled": "ઠીક છે, રદ કર્યું.",
        "near_expiry": "{n} બેચ જલ્દી એક્સપાયર થશે.",
        "near_expiry_none": "જલ્દી એક્સપાયર થતી દવા નથી.",
        "subs": "{name} ના {n} વિકલ્પ છે.",
        "stock_of": "{name} સ્ટોક {qty}.",
        "khata": "{party} નું ખાતું {amount} રૂપિયા.",
        "error": "કંઈક ખોટું થયું, ફરી પ્રયાસ કરો.",
        "edit": "બોલો, શું બદલવું છે?",
        "pin": "આ માટે માલિકનો PIN જોઈએ.",
        "role": "આ ફક્ત માલિક જોઈ શકે છે.",
        "reminders": "{n} લોકોને યાદ અપાવવાનું છે. PIN નાખો.",
        "reminders_ready": "રિમાઇન્ડર તૈયાર છે.",
    },
    "kn": {
        "bill_udhaar": "{party}, {amount} ರೂಪಾಯಿ ಸಾಲ. ಸರಿನಾ?",
        "bill_party": "{party}, {amount} ರೂಪಾಯಿ. ಸರಿನಾ?",
        "bill": "ಒಟ್ಟು {amount} ರೂಪಾಯಿ. ಸರಿನಾ?",
        "saved": "ಬಿಲ್ ಸೇವ್ ಆಯಿತು.",
        "repeat": "ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "suggest_type": "ಅರ್ಥವಾಗಲಿಲ್ಲ, ದಯವಿಟ್ಟು ಟೈಪ್ ಮಾಡಿ.",
        "which": "ಯಾವ {q}?",
        "not_found": "{q} ಸಿಗಲಿಲ್ಲ.",
        "day": "ಇಂದಿನ ಮಾರಾಟ {amount} ರೂಪಾಯಿ, {n} ಬಿಲ್.",
        "low": "{n} ವಸ್ತುಗಳು ಮುಗಿಯುತ್ತಿವೆ.",
        "stock_ok": "ಎಲ್ಲಾ ವಸ್ತುಗಳು ಸಾಕಷ್ಟಿವೆ.",
        "top": "ಹೆಚ್ಚು ಮಾರಾಟವಾದದ್ದು {name}, {qty}.",
        "top_none": "ಇನ್ನೂ ಮಾರಾಟ ಆಗಿಲ್ಲ.",
        "oos": "ಕ್ಷಮಿಸಿ, ಇದನ್ನು ಈಗ ಮಾಡಲಾಗುವುದಿಲ್ಲ.",
        "payment": "{party} ಅವರಿಂದ {amount} ರೂಪಾಯಿ ಬಂತು. ಸರಿನಾ?",
        "payment_out": "{party} ಅವರಿಗೆ {amount} ರೂಪಾಯಿ ಕೊಟ್ಟೆವು. ಸರಿನಾ?",
        "payment_saved": "ಪಾವತಿ ಸೇವ್ ಆಯಿತು.",
        "purchase": "{party} ಸರಕು, {amount} ರೂಪಾಯಿ. ಸ್ಟಾಕ್‌ಗೆ ಸೇರಿಸಲೇ?",
        "purchase_saved": "ಸ್ಟಾಕ್ ಸೇರಿಸಲಾಯಿತು.",
        "undo": "ಕೊನೆಯ ಎಂಟ್ರಿ {amount} ರೂಪಾಯಿ ತೆಗೆಯಲೇ? PIN ಹಾಕಿ.",
        "undone": "ಹಿಂಪಡೆಯಲಾಯಿತು.",
        "nothing_undo": "ತೆಗೆಯಲು ಏನೂ ಇಲ್ಲ.",
        "cancelled": "ಸರಿ, ರದ್ದು ಮಾಡಿದೆ.",
        "near_expiry": "{n} ಬ್ಯಾಚ್ ಬೇಗ ಎಕ್ಸ್‌ಪೈರ್ ಆಗುತ್ತವೆ.",
        "near_expiry_none": "ಬೇಗ ಎಕ್ಸ್‌ಪೈರ್ ಆಗುವ ಔಷಧಿ ಇಲ್ಲ.",
        "subs": "{name} ಗೆ {n} ಪರ್ಯಾಯಗಳಿವೆ.",
        "stock_of": "{name} ಸ್ಟಾಕ್ {qty}.",
        "khata": "{party} ಖಾತೆ {amount} ರೂಪಾಯಿ.",
        "error": "ಏನೋ ತಪ್ಪಾಯಿತು, ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
        "edit": "ಹೇಳಿ, ಏನು ಬದಲಾಯಿಸಬೇಕು?",
        "pin": "ಇದಕ್ಕೆ ಮಾಲೀಕರ PIN ಬೇಕು.",
        "role": "ಇದನ್ನು ಮಾಲೀಕರು ಮಾತ್ರ ನೋಡಬಹುದು.",
        "reminders": "{n} ಜನರಿಗೆ ನೆನಪಿಸಬೇಕು. PIN ಹಾಕಿ.",
        "reminders_ready": "ರಿಮೈಂಡರ್ ಸಿದ್ಧ.",
    },
}

# UI strings (onboarding + chrome), keyed by language.
UI: dict[str, dict[str, str]] = {
    "hi": {"ask_lang": "भाषा चुनिए", "ask_name": "दुकान का नाम बोलिए", "ask_type": "दुकान किस तरह की है?",
           "ask_gstin": "GSTIN है तो बोलिए, नहीं तो आगे बढ़िए", "ask_pin": "मालिक का 4 अंक का PIN रखिए",
           "ask_import": "पुराना डेटा (MARG/Excel) है?", "sample": "नमूना सामान डालिए", "upload": "फ़ाइल चुनिए",
           "start": "शुरू करें", "skip": "आगे", "kirana": "किराना", "chemist": "मेडिकल", "wholesale": "होलसेल",
           "restaurant": "रेस्टोरेंट", "sales": "आज बिक्री", "cash": "नकद", "udhaar": "उधार बाकी",
           "hold": "दबाकर बोलिए", "listening": "सुन रहा हूँ…", "type": "लिखें", "photo": "फ़ोटो",
           "ok": "ठीक है", "change": "बदलो", "cancel": "रद्द", "send": "भेजें", "pin": "PIN",
           "offline": "ऑफ़लाइन – लिखकर बिल बनाइए"},
    "hi-Latn": {"ask_lang": "Bhasha chuniye", "ask_name": "Dukaan ka naam boliye", "ask_type": "Dukaan kis tarah ki hai?",
                "ask_gstin": "GSTIN hai to boliye, nahi to aage badhiye", "ask_pin": "Maalik ka 4 ank ka PIN rakhiye",
                "ask_import": "Purana data (MARG/Excel) hai?", "sample": "Namuna saamaan daaliye", "upload": "File chuniye",
                "start": "Shuru karein", "skip": "Aage", "kirana": "Kirana", "chemist": "Medical", "wholesale": "Wholesale",
                "restaurant": "Restaurant", "sales": "Aaj bikri", "cash": "Nakad", "udhaar": "Udhaar baaki",
                "hold": "Dabakar boliye", "listening": "Sun raha hoon…", "type": "Likhein", "photo": "Photo",
                "ok": "Theek hai", "change": "Badlo", "cancel": "Radd", "send": "Bhejein", "pin": "PIN",
                "offline": "Offline – likhkar bill banaiye"},
    "ta": {"ask_lang": "மொழியைத் தேர்ந்தெடுக்கவும்", "ask_name": "கடையின் பெயரைச் சொல்லுங்கள்", "ask_type": "கடை வகை?",
           "ask_gstin": "GSTIN இருந்தால் சொல்லுங்கள்", "ask_pin": "உரிமையாளர் 4 இலக்க PIN", "ask_import": "பழைய தரவு (MARG/Excel) உள்ளதா?",
           "sample": "மாதிரி பொருட்கள்", "upload": "கோப்பைத் தேர்வு", "start": "தொடங்கு", "skip": "அடுத்து",
           "kirana": "மளிகை", "chemist": "மருந்தகம்", "wholesale": "மொத்த விற்பனை", "restaurant": "உணவகம்",
           "sales": "இன்று விற்பனை", "cash": "ரொக்கம்", "udhaar": "கடன் பாக்கி", "hold": "அழுத்திப் பேசுங்கள்",
           "listening": "கேட்கிறேன்…", "type": "டைப்", "photo": "படம்", "ok": "சரி", "change": "மாற்று",
           "cancel": "ரத்து", "send": "அனுப்பு", "pin": "PIN", "offline": "ஆஃப்லைன் – டைப் செய்து பில் போடுங்கள்"},
    "te": {"ask_lang": "భాష ఎంచుకోండి", "ask_name": "షాప్ పేరు చెప్పండి", "ask_type": "షాప్ రకం?",
           "ask_gstin": "GSTIN ఉంటే చెప్పండి", "ask_pin": "యజమాని 4 అంకెల PIN", "ask_import": "పాత డేటా (MARG/Excel) ఉందా?",
           "sample": "నమూనా వస్తువులు", "upload": "ఫైల్ ఎంచుకోండి", "start": "ప్రారంభించు", "skip": "తర్వాత",
           "kirana": "కిరాణా", "chemist": "మెడికల్", "wholesale": "హోల్‌సేల్", "restaurant": "రెస్టారెంట్",
           "sales": "ఈరోజు అమ్మకాలు", "cash": "నగదు", "udhaar": "అప్పు బాకీ", "hold": "నొక్కి మాట్లాడండి",
           "listening": "వింటున్నాను…", "type": "టైప్", "photo": "ఫోటో", "ok": "సరే", "change": "మార్చు",
           "cancel": "రద్దు", "send": "పంపు", "pin": "PIN", "offline": "ఆఫ్‌లైన్ – టైప్ చేసి బిల్ చేయండి"},
    "bn": {"ask_lang": "ভাষা বেছে নিন", "ask_name": "দোকানের নাম বলুন", "ask_type": "দোকানের ধরন?",
           "ask_gstin": "GSTIN থাকলে বলুন", "ask_pin": "মালিকের ৪ অঙ্কের PIN", "ask_import": "পুরনো ডেটা (MARG/Excel) আছে?",
           "sample": "নমুনা জিনিস", "upload": "ফাইল বাছুন", "start": "শুরু", "skip": "পরে",
           "kirana": "মুদি", "chemist": "ওষুধের দোকান", "wholesale": "পাইকারি", "restaurant": "রেস্টুরেন্ট",
           "sales": "আজ বিক্রি", "cash": "নগদ", "udhaar": "বাকি", "hold": "চেপে ধরে বলুন",
           "listening": "শুনছি…", "type": "টাইপ", "photo": "ছবি", "ok": "ঠিক আছে", "change": "বদলাও",
           "cancel": "বাতিল", "send": "পাঠাও", "pin": "PIN", "offline": "অফলাইন – টাইপ করে বিল করুন"},
    "mr": {"ask_lang": "भाषा निवडा", "ask_name": "दुकानाचे नाव सांगा", "ask_type": "दुकानाचा प्रकार?",
           "ask_gstin": "GSTIN असल्यास सांगा", "ask_pin": "मालकाचा ४ अंकी PIN", "ask_import": "जुना डेटा (MARG/Excel) आहे?",
           "sample": "नमुना वस्तू", "upload": "फाइल निवडा", "start": "सुरू करा", "skip": "पुढे",
           "kirana": "किराणा", "chemist": "मेडिकल", "wholesale": "घाऊक", "restaurant": "रेस्टॉरंट",
           "sales": "आज विक्री", "cash": "रोख", "udhaar": "उधारी बाकी", "hold": "दाबून बोला",
           "listening": "ऐकतोय…", "type": "टाइप", "photo": "फोटो", "ok": "बरोबर", "change": "बदला",
           "cancel": "रद्द", "send": "पाठवा", "pin": "PIN", "offline": "ऑफलाइन – टाइप करून बिल करा"},
    "gu": {"ask_lang": "ભાષા પસંદ કરો", "ask_name": "દુકાનનું નામ બોલો", "ask_type": "દુકાનનો પ્રકાર?",
           "ask_gstin": "GSTIN હોય તો બોલો", "ask_pin": "માલિકનો ૪ અંકનો PIN", "ask_import": "જૂનો ડેટા (MARG/Excel) છે?",
           "sample": "નમૂના વસ્તુઓ", "upload": "ફાઇલ પસંદ કરો", "start": "શરૂ કરો", "skip": "આગળ",
           "kirana": "કરિયાણા", "chemist": "મેડિકલ", "wholesale": "હોલસેલ", "restaurant": "રેસ્ટોરન્ટ",
           "sales": "આજનું વેચાણ", "cash": "રોકડ", "udhaar": "ઉધાર બાકી", "hold": "દબાવીને બોલો",
           "listening": "સાંભળું છું…", "type": "ટાઇપ", "photo": "ફોટો", "ok": "બરાબર", "change": "બદલો",
           "cancel": "રદ", "send": "મોકલો", "pin": "PIN", "offline": "ઓફલાઇન – ટાઇપ કરીને બિલ બનાવો"},
    "kn": {"ask_lang": "ಭಾಷೆ ಆಯ್ಕೆಮಾಡಿ", "ask_name": "ಅಂಗಡಿಯ ಹೆಸರು ಹೇಳಿ", "ask_type": "ಅಂಗಡಿ ಪ್ರಕಾರ?",
           "ask_gstin": "GSTIN ಇದ್ದರೆ ಹೇಳಿ", "ask_pin": "ಮಾಲೀಕರ 4 ಅಂಕಿಯ PIN", "ask_import": "ಹಳೆಯ ಡೇಟಾ (MARG/Excel) ಇದೆಯೇ?",
           "sample": "ಮಾದರಿ ವಸ್ತುಗಳು", "upload": "ಫೈಲ್ ಆಯ್ಕೆ", "start": "ಪ್ರಾರಂಭಿಸಿ", "skip": "ಮುಂದೆ",
           "kirana": "ದಿನಸಿ", "chemist": "ಔಷಧಾಲಯ", "wholesale": "ಸಗಟು", "restaurant": "ರೆಸ್ಟೋರೆಂಟ್",
           "sales": "ಇಂದಿನ ಮಾರಾಟ", "cash": "ನಗದು", "udhaar": "ಸಾಲ ಬಾಕಿ", "hold": "ಒತ್ತಿ ಮಾತನಾಡಿ",
           "listening": "ಕೇಳುತ್ತಿದ್ದೇನೆ…", "type": "ಟೈಪ್", "photo": "ಫೋಟೋ", "ok": "ಸರಿ", "change": "ಬದಲಿಸಿ",
           "cancel": "ರದ್ದು", "send": "ಕಳುಹಿಸಿ", "pin": "PIN", "offline": "ಆಫ್‌ಲೈನ್ – ಟೈಪ್ ಮಾಡಿ ಬಿಲ್ ಮಾಡಿ"},
}

_SCRIPT_LANG = [  # (start, end, lang)
    (0x0980, 0x09FF, "bn"), (0x0A80, 0x0AFF, "gu"), (0x0B80, 0x0BFF, "ta"), (0x0C00, 0x0C7F, "te"),
    (0x0C80, 0x0CFF, "kn"),
]


def detect_script(text: str) -> str:
    """'deva' | 'latn' | language code for single-language scripts."""
    counts: dict[str, int] = {}
    for ch in text:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            counts["deva"] = counts.get("deva", 0) + 1
            continue
        for a, b, lang in _SCRIPT_LANG:
            if a <= cp <= b:
                counts[lang] = counts.get(lang, 0) + 1
        if ch.isascii() and ch.isalpha():
            counts["latn"] = counts.get("latn", 0) + 1
    indic = {k: v for k, v in counts.items() if k != "latn"}
    if indic:
        return max(indic, key=indic.get)
    return "latn"


_MARATHI_HINTS = re.compile(r"(आहे|झाली|झाले|किती|आजची|काय|संपत|उधारी|दोन|यांचे|ला|चे|ची)")


def reply_lang(text: str, detected: str | None, shop_lang: str) -> str:
    """Pick the reply language+script from the user's own utterance."""
    script = detect_script(text)
    if script == "latn":
        if (detected or shop_lang) == "hi" or shop_lang == "hi":
            return "hi-Latn"
        return detected if detected in T else shop_lang
    if script == "deva":
        if detected == "mr" or (detected is None and _MARATHI_HINTS.search(text)):
            return "mr"
        return "hi"
    return script


def say(lang: str, key: str, **kw) -> str:
    table = T.get(lang) or T["hi-Latn"]
    tmpl = table.get(key) or T["hi-Latn"][key]
    return tmpl.format(**kw)


def ui(lang: str) -> dict:
    return UI.get(lang) or UI["hi-Latn"]


for _k in UI:
    UI[_k]["suggest_type"] = T[_k]["suggest_type"]
    UI[_k]["repeat"] = T[_k]["repeat"]


# Waiver (udhaar maafi) and new-item templates
_NEW_T = {
 "hi-Latn": {
  "waive": "{n} logon ka {amount} rupaye udhaar maaf karna hai? PIN daaliye.",
  "waive_one": "{party} ka {amount} rupaye udhaar maaf karna hai? PIN daaliye.",
  "waived": "Udhaar maaf kar diya.",
  "nothing_waive": "Kisi ka udhaar baaki nahi hai ji.",
  "add_item": "{name}, {amount} rupaye. Naya item jodun?",
  "item_added": "{name} jud gaya."
 },
 "hi": {
  "waive": "{n} लोगों का {amount} रुपये उधार माफ़ करना है? PIN डालिए।",
  "waive_one": "{party} का {amount} रुपये उधार माफ़ करना है? PIN डालिए।",
  "waived": "उधार माफ़ कर दिया।",
  "nothing_waive": "किसी का उधार बाकी नहीं है जी।",
  "add_item": "{name}, {amount} रुपये। नया सामान जोड़ूँ?",
  "item_added": "{name} जुड़ गया।"
 },
 "ta": {
  "waive": "{n} பேரின் {amount} ரூபாய் கடனை தள்ளுபடி செய்யவா? PIN போடுங்கள்.",
  "waive_one": "{party} கடன் {amount} ரூபாயை தள்ளுபடி செய்யவா? PIN போடுங்கள்.",
  "waived": "கடன் தள்ளுபடி செய்யப்பட்டது.",
  "nothing_waive": "யாருக்கும் கடன் பாக்கி இல்லை.",
  "add_item": "{name}, {amount} ரூபாய். புதிய பொருளாக சேர்க்கவா?",
  "item_added": "{name} சேர்க்கப்பட்டது."
 },
 "te": {
  "waive": "{n} మంది {amount} రూపాయల అప్పు మాఫీ చేయనా? PIN ఇవ్వండి.",
  "waive_one": "{party} అప్పు {amount} రూపాయలు మాఫీ చేయనా? PIN ఇవ్వండి.",
  "waived": "అప్పు మాఫీ చేశాను.",
  "nothing_waive": "ఎవరికీ అప్పు బాకీ లేదు.",
  "add_item": "{name}, {amount} రూపాయలు. కొత్త వస్తువుగా చేర్చనా?",
  "item_added": "{name} చేర్చబడింది."
 },
 "bn": {
  "waive": "{n} জনের {amount} টাকা বাকি মাফ করব? PIN দিন।",
  "waive_one": "{party}-এর {amount} টাকা বাকি মাফ করব? PIN দিন।",
  "waived": "বাকি মাফ করা হয়েছে।",
  "nothing_waive": "কারও বাকি নেই।",
  "add_item": "{name}, {amount} টাকা। নতুন জিনিস যোগ করব?",
  "item_added": "{name} যোগ হয়েছে।"
 },
 "mr": {
  "waive": "{n} जणांची {amount} रुपये उधारी माफ करायची? PIN टाका.",
  "waive_one": "{party} ची {amount} रुपये उधारी माफ करायची? PIN टाका.",
  "waived": "उधारी माफ केली.",
  "nothing_waive": "कोणाचीही उधारी बाकी नाही.",
  "add_item": "{name}, {amount} रुपये. नवीन वस्तू जोडू?",
  "item_added": "{name} जोडले."
 },
 "gu": {
  "waive": "{n} લોકોનું {amount} રૂપિયા ઉધાર માફ કરું? PIN નાખો.",
  "waive_one": "{party} નું {amount} રૂપિયા ઉધાર માફ કરું? PIN નાખો.",
  "waived": "ઉધાર માફ કર્યું.",
  "nothing_waive": "કોઈનું ઉધાર બાકી નથી.",
  "add_item": "{name}, {amount} રૂપિયા. નવી વસ્તુ ઉમેરું?",
  "item_added": "{name} ઉમેરાઈ ગયું."
 },
 "kn": {
  "waive": "{n} ಜನರ {amount} ರೂಪಾಯಿ ಸಾಲ ಮನ್ನಾ ಮಾಡಲೇ? PIN ಹಾಕಿ.",
  "waive_one": "{party} ಅವರ {amount} ರೂಪಾಯಿ ಸಾಲ ಮನ್ನಾ ಮಾಡಲೇ? PIN ಹಾಕಿ.",
  "waived": "ಸಾಲ ಮನ್ನಾ ಮಾಡಲಾಯಿತು.",
  "nothing_waive": "ಯಾರದೂ ಸಾಲ ಬಾಕಿ ಇಲ್ಲ.",
  "add_item": "{name}, {amount} ರೂಪಾಯಿ. ಹೊಸ ವಸ್ತು ಸೇರಿಸಲೇ?",
  "item_added": "{name} ಸೇರಿಸಲಾಯಿತು."
 }
}
for _k, _v in _NEW_T.items():
    T[_k].update(_v)


# Runtime tools: query_books / propose_changes / saved commands
_RT_KEYS = ["query_one", "query_many", "query_none", "plan", "plan_pin", "plan_done", "plan_error", "skill_saved", "skill_unknown", "skill_nothing", "skill_ran"]
_RT = {
 "hi-Latn": [
  "{label}: {value}.",
  "{n} nateeje mile ji.",
  "Koi nateeja nahi mila ji.",
  "{n} badlav taiyaar. Theek hai?",
  "{n} badlav taiyaar. PIN daaliye.",
  "Saare badlav ho gaye.",
  "Yeh nahi ho paaya: {msg}",
  "“{name}” command save ho gaya.",
  "“{q}” naam ka command nahi mila ji.",
  "Save karne ke liye pichhla kaam nahi mila ji.",
  "“{name}” chalaya."
 ],
 "hi": [
  "{label}: {value}।",
  "{n} नतीजे मिले जी।",
  "कोई नतीजा नहीं मिला जी।",
  "{n} बदलाव तैयार। ठीक है?",
  "{n} बदलाव तैयार। PIN डालिए।",
  "सारे बदलाव हो गए।",
  "यह नहीं हो पाया: {msg}",
  "“{name}” कमांड सेव हो गया।",
  "“{q}” नाम का कमांड नहीं मिला जी।",
  "सेव करने के लिए पिछला काम नहीं मिला जी।",
  "“{name}” चलाया।"
 ],
 "ta": [
  "{label}: {value}.",
  "{n} முடிவுகள் கிடைத்தன.",
  "முடிவு எதுவும் இல்லை.",
  "{n} மாற்றங்கள் தயார். சரியா?",
  "{n} மாற்றங்கள் தயார். PIN போடுங்கள்.",
  "எல்லா மாற்றங்களும் செய்யப்பட்டன.",
  "இதை செய்ய முடியவில்லை: {msg}",
  "“{name}” கட்டளை சேமிக்கப்பட்டது.",
  "“{q}” என்ற கட்டளை இல்லை.",
  "சேமிக்க முந்தைய வேலை இல்லை.",
  "“{name}” இயக்கப்பட்டது."
 ],
 "te": [
  "{label}: {value}.",
  "{n} ఫలితాలు వచ్చాయి.",
  "ఫలితాలు లేవు.",
  "{n} మార్పులు సిద్ధం. సరేనా?",
  "{n} మార్పులు సిద్ధం. PIN ఇవ్వండి.",
  "అన్ని మార్పులు చేశాను.",
  "ఇది కుదరలేదు: {msg}",
  "“{name}” కమాండ్ సేవ్ అయింది.",
  "“{q}” అనే కమాండ్ లేదు.",
  "సేవ్ చేయడానికి ముందటి పని లేదు.",
  "“{name}” నడిపాను."
 ],
 "bn": [
  "{label}: {value}।",
  "{n}টি ফলাফল পাওয়া গেছে।",
  "কোনো ফলাফল নেই।",
  "{n}টি পরিবর্তন তৈরি। ঠিক আছে?",
  "{n}টি পরিবর্তন তৈরি। PIN দিন।",
  "সব পরিবর্তন করা হয়েছে।",
  "এটা করা গেল না: {msg}",
  "“{name}” কমান্ড সেভ হয়েছে।",
  "“{q}” নামে কোনো কমান্ড নেই।",
  "সেভ করার মতো আগের কাজ নেই।",
  "“{name}” চালানো হলো।"
 ],
 "mr": [
  "{label}: {value}.",
  "{n} निकाल मिळाले.",
  "काहीही निकाल नाही.",
  "{n} बदल तयार. बरोबर आहे?",
  "{n} बदल तयार. PIN टाका.",
  "सर्व बदल झाले.",
  "हे झाले नाही: {msg}",
  "“{name}” कमांड सेव्ह झाली.",
  "“{q}” नावाची कमांड नाही.",
  "सेव्ह करण्यासाठी आधीचे काम नाही.",
  "“{name}” चालवले."
 ],
 "gu": [
  "{label}: {value}.",
  "{n} પરિણામ મળ્યા.",
  "કોઈ પરિણામ નથી.",
  "{n} ફેરફાર તૈયાર. બરાબર છે?",
  "{n} ફેરફાર તૈયાર. PIN નાખો.",
  "બધા ફેરફાર થઈ ગયા.",
  "આ ન થયું: {msg}",
  "“{name}” કમાન્ડ સેવ થયો.",
  "“{q}” નામનો કમાન્ડ નથી.",
  "સેવ કરવા માટે અગાઉનું કામ નથી.",
  "“{name}” ચલાવ્યો."
 ],
 "kn": [
  "{label}: {value}.",
  "{n} ಫಲಿತಾಂಶಗಳು ಸಿಕ್ಕಿವೆ.",
  "ಯಾವುದೇ ಫಲಿತಾಂಶ ಇಲ್ಲ.",
  "{n} ಬದಲಾವಣೆಗಳು ಸಿದ್ಧ. ಸರಿನಾ?",
  "{n} ಬದಲಾವಣೆಗಳು ಸಿದ್ಧ. PIN ಹಾಕಿ.",
  "ಎಲ್ಲಾ ಬದಲಾವಣೆಗಳು ಆಯಿತು.",
  "ಇದು ಆಗಲಿಲ್ಲ: {msg}",
  "“{name}” ಕಮಾಂಡ್ ಸೇವ್ ಆಯಿತು.",
  "“{q}” ಹೆಸರಿನ ಕಮಾಂಡ್ ಇಲ್ಲ.",
  "ಸೇವ್ ಮಾಡಲು ಹಿಂದಿನ ಕೆಲಸ ಇಲ್ಲ.",
  "“{name}” ನಡೆಸಲಾಯಿತು."
 ]
}
for _k, _v in _RT.items():
    T[_k].update(dict(zip(_RT_KEYS, _v)))

_UNDO_PLAN = {"hi-Latn": "Pichhla badlav “{summary}” hatana hai? PIN daaliye.", "hi": "पिछला बदलाव “{summary}” हटाना है? PIN डालिए।", "ta": "கடைசி மாற்றம் “{summary}” நீக்கவா? PIN போடுங்கள்.", "te": "చివరి మార్పు “{summary}” తీసేయనా? PIN ఇవ్వండి.", "bn": "শেষ পরিবর্তন “{summary}” বাদ দেব? PIN দিন।", "mr": "शेवटचा बदल “{summary}” काढू? PIN टाका.", "gu": "છેલ્લો ફેરફાર “{summary}” કાઢી નાખું? PIN નાખો.", "kn": "ಕೊನೆಯ ಬದಲಾವಣೆ “{summary}” ತೆಗೆಯಲೇ? PIN ಹಾಕಿ."}
for _k, _v in _UNDO_PLAN.items():
    T[_k]['undo_plan'] = _v


# Custom shop types in onboarding
_UI_CUSTOM = {
 "other": {
  "hi": "कुछ और",
  "hi-Latn": "Kuch aur",
  "ta": "வேறு",
  "te": "ఇతర",
  "bn": "অন্য",
  "mr": "इतर",
  "gu": "અન્ય",
  "kn": "ಬೇರೆ"
 },
 "other_hint": {
  "hi": "अपनी दुकान के बारे में बोलिए या लिखिए",
  "hi-Latn": "Apni dukaan ke baare mein boliye ya likhiye",
  "ta": "உங்கள் கடை பற்றி சொல்லுங்கள் அல்லது எழுதுங்கள்",
  "te": "మీ షాప్ గురించి చెప్పండి లేదా రాయండి",
  "bn": "আপনার দোকানের কথা বলুন বা লিখুন",
  "mr": "तुमच्या दुकानाबद्दल सांगा किंवा लिहा",
  "gu": "તમારી દુકાન વિશે બોલો અથવા લખો",
  "kn": "ನಿಮ್ಮ ಅಂಗಡಿಯ ಬಗ್ಗೆ ಹೇಳಿ ಅಥವಾ ಬರೆಯಿರಿ"
 },
 "suggest": {
  "hi": "सुझाए गए सामान",
  "hi-Latn": "Sujhaaye gaye saamaan",
  "ta": "பரிந்துரைக்கப்பட்ட பொருட்கள்",
  "te": "సూచించిన వస్తువులు",
  "bn": "প্রস্তাবিত জিনিস",
  "mr": "सुचवलेल्या वस्तू",
  "gu": "સૂચવેલી વસ્તુઓ",
  "kn": "ಸೂಚಿಸಿದ ವಸ್ತುಗಳು"
 },
 "empty": {
  "hi": "खाली से शुरू",
  "hi-Latn": "Khaali se shuru",
  "ta": "காலியாகத் தொடங்கு",
  "te": "ఖాళీగా ప్రారంభించు",
  "bn": "খালি দিয়ে শুরু",
  "mr": "रिकाम्याने सुरू करा",
  "gu": "ખાલીથી શરૂ કરો",
  "kn": "ಖಾಲಿಯಾಗಿ ಪ್ರಾರಂಭಿಸಿ"
 },
 "estimates": {
  "hi": "दाम अंदाज़न हैं, बाद में बदल सकते हैं",
  "hi-Latn": "Daam andaazan hain, baad mein badal sakte hain",
  "ta": "விலைகள் தோராயமானவை, பிறகு மாற்றலாம்",
  "te": "ధరలు అంచనా మాత్రమే, తర్వాత మార్చవచ్చు",
  "bn": "দাম আনুমানিক, পরে বদলানো যাবে",
  "mr": "किंमती अंदाजे आहेत, नंतर बदलता येतील",
  "gu": "ભાવ અંદાજિત છે, પછી બદલી શકાય",
  "kn": "ಬೆಲೆಗಳು ಅಂದಾಜು, ನಂತರ ಬದಲಾಯಿಸಬಹುದು"
 }
}
for _key, _by_lang in _UI_CUSTOM.items():
    for _l, _txt in _by_lang.items():
        UI[_l][_key] = _txt

_PARTY_T = {"hi-Latn": ["{name} ka naya khata kholun?", "{name} ka khata khul gaya.", "{name} ka khata pehle se hai ji."], "hi": ["{name} का नया खाता खोलूँ?", "{name} का खाता खुल गया।", "{name} का खाता पहले से है जी।"], "ta": ["{name} க்கு புதிய கணக்கு தொடங்கவா?", "{name} கணக்கு தொடங்கப்பட்டது.", "{name} கணக்கு ஏற்கனவே உள்ளது."], "te": ["{name} కి కొత్త ఖాతా తెరవనా?", "{name} ఖాతా తెరిచాను.", "{name} ఖాతా ఇప్పటికే ఉంది."], "bn": ["{name}-এর নতুন খাতা খুলব?", "{name}-এর খাতা খোলা হয়েছে।", "{name}-এর খাতা আগে থেকেই আছে।"], "mr": ["{name} चे नवीन खाते उघडू?", "{name} चे खाते उघडले.", "{name} चे खाते आधीच आहे."], "gu": ["{name} નું નવું ખાતું ખોલું?", "{name} નું ખાતું ખુલી ગયું.", "{name} નું ખાતું પહેલેથી છે."], "kn": ["{name} ಅವರ ಹೊಸ ಖಾತೆ ತೆರೆಯಲೇ?", "{name} ಖಾತೆ ತೆರೆಯಲಾಯಿತು.", "{name} ಖಾತೆ ಈಗಾಗಲೇ ಇದೆ."]}
for _k, _v in _PARTY_T.items():
    T[_k].update(dict(zip(['party_new', 'party_added', 'party_exists'], _v)))

for _k in T:
    T[_k]["query_one"] = "{label}: {value}"

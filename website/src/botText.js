// The bot's fixed lines, copied from backend/.../bot/AnswerFormatter.java. A test checks that they still match.
export const VERIFY = {
  hi: '⚠️ यह कोई आधिकारिक निर्णय नहीं है। आवेदन करने से पहले आधिकारिक वेबसाइट पर ज़रूर जाँच लें।',
  en: '⚠️ This is not an official decision. Please verify on the official website before applying.',
};

export const NO_MATCH = {
  hi: 'माफ़ कीजिए, इस सवाल के बारे में मेरे पास अभी जाँची हुई जानकारी नहीं है। योजना का नाम लिखकर पूछें।',
  en: "Sorry, I don't have verified information about this yet. Try asking with the scheme's name.",
};

export const ENROLMENT = {
  en: 'according to the official website, new applications may not be accepted right now. Check the status on the website before applying.',
};

export const SOURCES = { hi: '📚 स्रोत:', en: '📚 Sources:' };

/** '2026-12-05' -> ' (verified: 05-12-2026)' */
export function verifiedNote(isoDate, lang) {
  return ` (${lang === 'hi' ? 'जाँचा गया' : 'verified'}: ${isoDate.split('-').reverse().join('-')})`;
}

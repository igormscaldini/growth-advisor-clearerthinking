// Rules for scoreboard nicknames, the only text people can make public in Unstuck. Pure functions
// (no network), so they are fully unit-tested.
"use strict";
const { RegExpMatcher, englishDataset, englishRecommendedTransformers } = require("obscenity");

const englishMatcher = new RegExpMatcher({ ...englishDataset.build(), ...englishRecommendedTransformers });

// Words obscenity's English list does not cover: common profanity and slurs in Portuguese,
// Spanish, French, German and Italian (Unstuck has non-native English users), hate symbols and
// sexual terms. Long words match anywhere in the squashed text ("xxputaria" still matches
// "putaria"); words of 5 letters or fewer match only as whole words, so "reputation" never
// matches "puta".
const EXTRA_WORDS = [
  // Portuguese
  "porra", "caralho", "buceta", "puta", "putaria", "viado", "foder", "fodase", "foda", "merda", "cacete", "piroca",
  "xoxota", "arrombado", "corno", "otario", "vagabunda", "punheta",
  // Spanish
  "pendejo", "cabron", "mierda", "joder", "verga", "chingar", "chingada", "maricon", "culero", "gilipollas", "zorra",
  "concha", "pinche", "coño", "cono",
  // French
  "putain", "salope", "connard", "connasse", "encule", "enculer", "merde", "nique", "batard",
  // German
  "scheisse", "scheiße", "fotze", "hurensohn", "arschloch", "wichser", "schlampe", "missgeburt",
  // Italian
  "cazzo", "stronzo", "vaffanculo", "puttana", "troia", "minchia",
  // hate and sexual
  "hitler", "nazi", "heil", "kkk", "isis", "porn", "porno", "nude", "nudes", "horny", "onlyfans", "xxx", "sexy",
  "hentai", "milf", "rape", "rapist", "pedo", "incel",
];
const RESERVED = [
  "admin", "administrator", "moderator", "mod", "mods", "staff", "official", "support", "system", "clearerthinking",
  "clearer", "unstuck", "spencer", "greenberg", "owner", "null", "undefined", "anonymous", "bot",
];

const LEET = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s", "!": "i", "|": "i" };

// Lower case, accents removed, look-alike digits turned into letters.
function plain(text) {
  return String(text)
    .normalize("NFKD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/[0134578@$!|]/g, (c) => LEET[c]);
}

function tokens(text) {
  return plain(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
}

// "f u c k", "f.u.c.k" and "fuuuck" all squash to something the word lists catch.
function squash(text) {
  return plain(text).replace(/[^\p{L}\p{N}]+/gu, "").replace(/(.)\1+/gu, "$1");
}

const EXTRA_LONG = EXTRA_WORDS.filter((w) => w.length > 5).map((w) => squash(w));
const EXTRA_SHORT = new Set(EXTRA_WORDS.filter((w) => w.length <= 5).map((w) => plain(w)));

function isOffensive(text) {
  if (englishMatcher.hasMatch(String(text))) return true;
  const squashed = squash(text);
  // A string spaced out letter by letter ("f u c k") is checked again as one word.
  if (englishMatcher.hasMatch(squashed)) return true;
  if (EXTRA_LONG.some((w) => squashed.includes(w))) return true;
  const words = tokens(text);
  if (words.some((w) => EXTRA_SHORT.has(w) || EXTRA_SHORT.has(w.replace(/(.)\1+/gu, "$1")))) return true;
  return EXTRA_SHORT.has(squashed);
}

const TLDS = "com|net|org|io|co|me|ly|gg|app|xyz|info|biz|tv|link|ru|de|br|uk|us|ai|dev|site|online|shop|top|club|to|cc|be|fr|es|it|pt|in|ca|au";
const RE_URL = new RegExp(`(https?:|www\\.|\\b[\\p{L}\\p{N}-]+\\s*(?:\\.|\\(dot\\)|\\[dot\\]|\\sdot\\s)\\s*(?:${TLDS})\\b)`, "iu");
const RE_EMAIL = /[\p{L}\p{N}._%+-]+\s*(?:@|\(at\)|\[at\]|\sat\s)\s*[\p{L}\p{N}-]+\s*(?:\.|\(dot\)|\[dot\]|\sdot\s)\s*[a-z]{2,}/iu;
const RE_HANDLE = /(^|[^\p{L}\p{N}])@[\p{L}\p{N}_.]{2,}/u;
const RE_PLATFORM = /\b(whats\s?app|wa\.me|telegram|tg|insta(gram)?|ig|snap(chat)?|discord|signal|kik|wechat|line\s?id|tik\s?tok|facebook|fb|linkedin|twitter|x\.com|venmo|paypal|cash\s?app|zelle|pix|onlyfans|skype|reddit|youtube|twitch|patreon|gofundme)\b/iu;
const RE_ASK_CONTACT = /\b(dm|pm|message|msg|text|call|email|e-mail|mail|add|follow|contact|hmu|ping|find)\s+me\b|\bmy\s+(number|phone|cell|email|e-mail|address|insta|ig|snap|handle|profile|account|channel|page|discord|telegram|whatsapp)\b/iu;
const RE_ADDRESS = /\b\d{1,5}\s+(?:[\p{L}]+\s+){0,3}(street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr|court|ct|way|place|pl|rua|avenida|av|calle|strasse|straße|rue)\b/iu;
const RE_ID_NUMBER = /\b\d{3}-\d{2}-\d{4}\b|\b(?:\d[ -]?){13,19}\b/; // SSN, card numbers

// 7 or more digits close together (phone numbers, written with any separators).
function hasPhone(text) {
  const runs = String(text).match(/\+?\d[\d\s().\-/]{5,}\d/g) || [];
  return runs.some((r) => (r.match(/\d/g) || []).length >= 7);
}

// Contact details or other ways to reach a person: never allowed in a nickname.
function contactReason(text) {
  const t = String(text);
  if (RE_EMAIL.test(t)) return "contact";
  if (RE_URL.test(t)) return "link";
  if (hasPhone(t) || RE_ID_NUMBER.test(t)) return "contact";
  if (RE_HANDLE.test(t) || RE_PLATFORM.test(t) || RE_ASK_CONTACT.test(t)) return "contact";
  if (RE_ADDRESS.test(t)) return "personal";
  return null;
}

function normalize(text) {
  return String(text ?? "")
    .normalize("NFKC")
    .replace(/[\u0000-\u001f\u007f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const NICK_MIN = 2;
const NICK_MAX = 20;

// A nickname: 2 to 20 characters; letters (any alphabet) and digits, with single spaces, dots,
// hyphens or underscores between them; at least two letters; no run of 5+ digits; nothing
// offensive, reserved or link-like. Returns { ok, nickname, key } or { ok: false, reason }.
// key is the form used to keep nicknames unique ("Night Owl", "night_owl" and "N1ght0wl" clash).
function checkNickname(raw) {
  const nick = normalize(raw);
  const length = Array.from(nick).length;
  if (length < NICK_MIN) return { ok: false, reason: "short" };
  if (length > NICK_MAX) return { ok: false, reason: "long" };
  if (!/^[\p{L}\p{N}](?:[\p{L}\p{N}]|[ ._-](?=[\p{L}\p{N}]))*$/u.test(nick)) return { ok: false, reason: "characters" };
  if ((nick.match(/\p{L}/gu) || []).length < 2) return { ok: false, reason: "letters" };
  if (/\d{5,}/.test(nick) || /(.)\1{3,}/u.test(nick)) return { ok: false, reason: "pattern" };
  if (contactReason(nick) || /\bwww\b/i.test(nick)) return { ok: false, reason: "link" };
  if (isOffensive(nick)) return { ok: false, reason: "offensive" };
  const key = squash(nick);
  const words = tokens(nick);
  if (RESERVED.some((r) => key === r || words.includes(r) || (r.length > 5 && key.includes(r)))) return { ok: false, reason: "reserved" };
  return { ok: true, nickname: nick, key };
}

const NICK_MESSAGES = {
  short: "That's too short. Use 2 to 20 characters.",
  long: "That's too long. Use 2 to 20 characters.",
  characters: "Use letters and numbers only, with single spaces, dots, hyphens or underscores between them.",
  letters: "Include at least two letters.",
  pattern: "That looks like a number or a typo. Try a different nickname.",
  link: "Nicknames can't contain links, handles or contact details.",
  offensive: "That nickname isn't allowed. Try a different one.",
  reserved: "That nickname is reserved. Try a different one.",
  taken: "Someone else is using that nickname. Try a different one.",
  banned: "That nickname isn't allowed. Try a different one.",
  limited: "Too many nickname changes today. Try again tomorrow.",
};

module.exports = { normalize, plain, squash, tokens, isOffensive, contactReason, checkNickname, NICK_MESSAGES, NICK_MAX };

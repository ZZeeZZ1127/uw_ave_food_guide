// "Is it open now?" worked out from Dudu's hoursWeekly and holidayHours.
// Pure functions: no page, no global state. Always Seattle time, wherever the reader is.

var HOURS_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
var HOURS_DAYS_ZH = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
var CLOSING_SOON = 45; // minutes
var LATE_FROM = 23 * 60;

// { iso: "2026-12-29", day: 0 (Monday) .. 6, minutes: since midnight }
function seattleClock(date) {
  var p = {};
  new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Los_Angeles", hourCycle: "h23", weekday: "short",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }).formatToParts(date || new Date()).forEach(function (x) { p[x.type] = x.value; });
  return {
    iso: p.year + "-" + p.month + "-" + p.day,
    day: HOURS_DAYS.indexOf(p.weekday.toLowerCase()),
    minutes: Number(p.hour) * 60 + Number(p.minute),
  };
}

function shiftDay(clock, n) {
  var d = new Date(clock.iso + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return { iso: d.toISOString().slice(0, 10), day: (((clock.day + n) % 7) + 7) % 7 };
}

function toMinutes(hhmm) {
  var p = hhmm.split(":");
  return Number(p[0]) * 60 + Number(p[1]);
}
function clockText(minutes) {
  var m = minutes % 1440;
  return Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0");
}

// A holiday's free text -> ranges; [] = closed; null = cannot tell.
function holidayRanges(text) {
  var ranges = [];
  var re = /(\d{1,2}:\d{2})\s*[–—~-]\s*(\d{1,2}:\d{2})/g;
  var m;
  while ((m = re.exec(text))) ranges.push([m[1], m[2]]);
  if (ranges.length) return ranges;
  return /休息|关门|不营业|closed/i.test(text) ? [] : null;
}

// Opening ranges on one date, in minutes; an end past 1440 is after midnight. null = unknown.
function rangesOn(info, date) {
  var holiday = (info.holidayHours || []).filter(function (h) { return h.date === date.iso; })[0];
  var ranges = holiday ? holidayRanges(holiday.text) : (info.hoursWeekly || {})[HOURS_DAYS[date.day]];
  if (!ranges) return null;
  return ranges
    .map(function (r) {
      var from = toMinutes(r[0]);
      var to = toMinutes(r[1]);
      return [from, to <= from ? to + 1440 : to];
    })
    .sort(function (a, b) { return a[0] - b[0]; });
}

function openUntil(end, now) {
  var when = end === 1440 ? "午夜" : (end > 1440 || end < 420 ? "凌晨 " : " ") + clockText(end);
  if (end - now <= CLOSING_SOON) return { state: "soon", text: "快打烊了，到" + when };
  return { state: "open", text: "营业中，到" + when };
}

// state: open | soon | shut | unknown | paused (temporarily closed) | gone (closed for good)
function openStatus(info, clock) {
  if (info.status === "permanently_closed") return { state: "gone", text: "已歇业" };
  if (info.status === "temporarily_closed") return { state: "paused", text: "暂停营业" };
  var now = clock.minutes;
  var i;

  var before = rangesOn(info, shiftDay(clock, -1)) || []; // still open from last night?
  for (i = 0; i < before.length; i++) {
    if (before[i][1] - 1440 > now) return openUntil(before[i][1] - 1440, now);
  }

  var today = rangesOn(info, clock);
  if (!today) return { state: "unknown", text: "营业时间待确认" };
  for (i = 0; i < today.length; i++) {
    if (today[i][0] === 0 && today[i][1] === 1440) return { state: "open", text: "24 小时营业" };
    if (now >= today[i][0] && now < today[i][1]) return openUntil(today[i][1], now);
    if (now < today[i][0]) return { state: "shut", text: "还没开，" + clockText(today[i][0]) + " 开门" };
  }

  var word = today.length ? "已打烊" : "今天休息";
  for (i = 1; i <= 7; i++) {
    var date = shiftDay(clock, i);
    var ranges = rangesOn(info, date);
    if (!ranges) break; // do not promise a day we know nothing about
    if (ranges.length) {
      return {
        state: "shut",
        text: word + "，" + (i === 1 ? "明天" : HOURS_DAYS_ZH[date.day]) + " " + clockText(ranges[0][0]) + " 开门",
      };
    }
  }
  return { state: "shut", text: word };
}

function isOpenState(state) {
  return state === "open" || state === "soon";
}

// Open until 23:00 or later tonight. Before 5 am, "tonight" is still last night.
function opensLate(info, clock) {
  if (info.status === "permanently_closed" || info.status === "temporarily_closed") return false;
  var ranges = rangesOn(info, clock.minutes < 300 ? shiftDay(clock, -1) : clock);
  return !!ranges && ranges.some(function (r) { return r[1] >= LATE_FROM; });
}

if (typeof module !== "undefined") {
  module.exports = { seattleClock: seattleClock, openStatus: openStatus, opensLate: opensLate, isOpenState: isOpenState };
}

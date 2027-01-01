// The dish drawings: one per kind of food, each with its own ground colour.
// Used on the storefronts, the cards, the map pins and the order slip.
// 100 x 100, light from the top left, flat shapes with one shadow plane.

function artBowl(color, shade, soup) {
  return (
    '<path d="M38 83h24v7H38z" fill="' + shade + '"/>' +
    '<path d="M12 50h76c0 23-16 37-38 37S12 73 12 50z" fill="' + color + '"/>' +
    '<path d="M88 50c0 23-16 37-38 37 15-6 23-19 24-37z" fill="' + shade + '"/>' +
    '<ellipse cx="50" cy="50" rx="38" ry="11" fill="#fff"/><ellipse cx="50" cy="51" rx="33" ry="8" fill="' + soup + '"/>'
  );
}
function artFish(body, shade, fin) {
  return (
    '<path d="M70 50l24-20c-5 13-5 27 0 40z" fill="' + fin + '"/><path d="M38 30c8-13 22-13 30-7l-8 14z" fill="' + fin + '"/>' +
    '<path d="M6 52c14-28 48-32 74-2-26 32-60 28-74 2z" fill="' + body + '"/>' +
    '<path d="M6 52c14 26 48 30 74-2-24 12-50 14-74 2z" fill="' + shade + '"/>' +
    '<circle cx="24" cy="46" r="5" fill="#fff"/><circle cx="24" cy="46" r="2.5" fill="#2a1840"/>' +
    '<path d="M37 37c6 9 6 19 0 28M50 38c5 7 5 14 0 21M62 42c3 5 3 9 0 14" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="3" stroke-linecap="round"/>'
  );
}
function artCup(tea, shade, dots) {
  return (
    '<path d="M57 4l7 2-9 30-7-2z" fill="#e5322d"/>' +
    '<path d="M24 32h52l-6 58c0 3-3 5-6 5H36c-3 0-6-2-6-5z" fill="#fff"/>' +
    '<path d="M27 44h46l-5 44c0 3-2 4-4 4H36c-2 0-4-1-4-4z" fill="' + tea + '"/><path d="M61 44h12l-5 44c0 3-2 4-4 4h-9z" fill="' + shade + '"/>' +
    '<rect x="20" y="26" width="60" height="9" rx="4.5" fill="#2a1840"/>' +
    [[38, 84], [48, 86], [58, 83], [43, 76], [54, 75], [63, 76], [36, 74]].map(function (p) {
      return '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="4.6" fill="' + dots + '"/>';
    }).join("")
  );
}
var ART_CHILI =
  '<path d="M20 41c10 12 28 13 45 1-6 18-38 22-45-1z" fill="#e5322d"/><path d="M20 41c-3-2-4-6-3-9" stroke="#1d7a4c" stroke-width="4" fill="none" stroke-linecap="round"/>';

var ART = {
  noodles: { bg: "#ffd45c", svg:
    '<path d="M44 14v36M50 12v38M56 12v38M62 14v36" stroke="#fff3c9" stroke-width="4.5"/>' +
    '<path d="M96 2L36 21M98 12L38 27" stroke="#8a3b1c" stroke-width="4" stroke-linecap="round"/>' +
    artBowl("#e5322d", "#b31f22", "#f08a24") +
    '<path d="M36 50c6-5 10 5 16 0s10 5 16 0" fill="none" stroke="#fff3c9" stroke-width="4"/>' +
    '<ellipse cx="29" cy="49" rx="9" ry="5" fill="#fff"/><circle cx="29" cy="49" r="3.4" fill="#ff9d1c"/><path d="M68 46l12 2-9 5z" fill="#1d8a56"/>' +
    '<path d="M24 66c8 8 18 11 26 11" stroke="#fff" stroke-opacity=".5" stroke-width="3" fill="none" stroke-linecap="round"/>' },
  malatang: { bg: "#ffb3c4", svg:
    '<path d="M30 50L20 12M70 48l6-34" stroke="#b9803f" stroke-width="3.5"/><circle cx="21" cy="18" r="8" fill="#fff"/><circle cx="25" cy="32" r="8" fill="#f7c25a"/><rect x="66" y="16" width="16" height="10" rx="3" fill="#ff9450"/><rect x="64" y="30" width="16" height="10" rx="3" fill="#1d8a56"/>' +
    artBowl("#2f6fd0", "#1f4f9e", "#d42a20") +
    '<circle cx="44" cy="50" r="5" fill="#fff"/><path d="M52 49l12-3 2 6-11 2z" fill="#ffd45c"/><circle cx="34" cy="52" r="3" fill="#7d120f"/><circle cx="72" cy="51" r="3" fill="#7d120f"/>' },
  chili: { bg: "#ff9d6b", svg:
    '<ellipse cx="50" cy="66" rx="45" ry="22" fill="#d9e6f5"/><ellipse cx="50" cy="62" rx="45" ry="22" fill="#fff"/><ellipse cx="50" cy="62" rx="33" ry="14" fill="#a81f16"/>' +
    '<path d="M24 60c4-18 20-22 26-22s24 4 27 22c-10 12-42 12-53 0z" fill="#c8431f"/><path d="M50 38c10 0 24 4 27 22-6 7-18 9-29 9 12-8 12-21 2-31z" fill="#962c14"/>' +
    '<g transform="translate(6 8)">' + ART_CHILI + '</g><g transform="translate(96 2) scale(-.8 .8)">' + ART_CHILI + '</g><circle cx="42" cy="66" r="3" fill="#ffd45c"/><circle cx="60" cy="68" r="3" fill="#ffd45c"/><path d="M50 60l8-3" stroke="#49b27c" stroke-width="4" stroke-linecap="round"/>' },
  hotpot: { bg: "#ffc02e", svg:
    '<path d="M20 74h60l6 16H14z" fill="#2a1840"/><path d="M42 82c0-5 4-6 4-11 5 3 10 6 9 11z" fill="#4db4f0"/>' +
    '<path d="M2 44h12v8H2zM86 44h12v8H86z" fill="#5d5470"/><path d="M9 44h82c0 20-14 32-41 32S9 64 9 44z" fill="#a9a5b8"/><path d="M91 44c0 20-14 32-41 32 18-5 26-17 27-32z" fill="#7a748f"/>' +
    '<ellipse cx="50" cy="42" rx="42" ry="20" fill="#dcd9e6"/><ellipse cx="50" cy="42" rx="37" ry="16" fill="#d42a20"/>' +
    '<path d="M50 26c26 0 37 8 37 16s-11 16-37 16c12-5 11-12 0-16s-12-11 0-16z" fill="#fff0cf"/>' +
    '<path d="M50 26c-12 5-11 12 0 16s12 11 0 16" fill="none" stroke="#dcd9e6" stroke-width="3.5"/>' +
    '<circle cx="28" cy="38" r="3.5" fill="#7d120f"/><circle cx="36" cy="49" r="3.5" fill="#7d120f"/><path d="M20 44c4 5 9 5 13 1" stroke="#ff8a5c" stroke-width="4" fill="none" stroke-linecap="round"/><circle cx="66" cy="36" r="5" fill="#fff"/><circle cx="74" cy="46" r="4" fill="#ff9d1c"/><path d="M60 47l9 4" stroke="#1d8a56" stroke-width="5" stroke-linecap="round"/>' },
  dumpling: { bg: "#8fdcc0", svg:
    '<path d="M36 22c-5-6 5-9 0-16M52 18c-5-6 5-9 0-16M68 22c-5-6 5-9 0-16" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>' +
    '<path d="M16 54c0-16 9-24 17-26 8 2 17 10 17 26zM50 54c0-16 9-24 17-26 8 2 17 10 17 26z" fill="#fff"/><path d="M31 56c0-18 10-27 19-29 9 2 19 11 19 29z" fill="#fff8ea"/><path d="M50 27c9 2 19 11 19 29H56c3-12 0-22-6-29z" fill="#ead9bd"/>' +
    '<path d="M50 28l-9 13M50 28v15M50 28l9 13" stroke="#cdb48c" stroke-width="2.5" stroke-linecap="round"/>' +
    '<rect x="8" y="52" width="84" height="17" rx="4" fill="#e6a95a"/><path d="M70 52h18a4 4 0 014 4v9a4 4 0 01-4 4H70z" fill="#c4823a"/><rect x="8" y="58" width="84" height="4" fill="#a8652a"/>' +
    '<rect x="8" y="72" width="84" height="19" rx="4" fill="#e6a95a"/><path d="M70 72h18a4 4 0 014 4v11a4 4 0 01-4 4H70z" fill="#c4823a"/><rect x="8" y="79" width="84" height="4" fill="#a8652a"/>' },
  skewers: { bg: "#b7a5f5", svg:
    [0, 1, 2].map(function (i) {
      return '<g transform="translate(' + (i * 23 - 20) + " " + (i * 5 - 3) + ') rotate(18 50 50)"><path d="M50 4v94" stroke="#f3d9a4" stroke-width="4" stroke-linecap="round"/>' +
        '<rect x="39" y="12" width="22" height="16" rx="6" fill="#a8401f"/><rect x="40" y="30" width="20" height="8" rx="4" fill="' + (i % 2 ? "#ffd45c" : "#2ba065") + '"/><rect x="39" y="40" width="22" height="16" rx="6" fill="#c5532a"/><rect x="39" y="58" width="22" height="16" rx="6" fill="#a8401f"/>' +
        '<path d="M44 16h8M44 44h8M44 62h8" stroke="#ff9d6b" stroke-width="3" stroke-linecap="round"/></g>';
    }).join("") },
  bento: { bg: "#ffa1a8", svg:
    '<rect x="6" y="18" width="88" height="70" rx="12" fill="#7d120f"/><rect x="6" y="14" width="88" height="68" rx="12" fill="#c9251f"/><rect x="12" y="20" width="76" height="56" rx="7" fill="#7d120f"/>' +
    '<rect x="15" y="23" width="36" height="50" rx="5" fill="#fff"/><circle cx="33" cy="48" r="7" fill="#e5322d"/><path d="M22 31l3 2M42 30l3 3M22 64l3-2M41 65l3-2" stroke="#2a1840" stroke-width="2.5" stroke-linecap="round"/>' +
    '<rect x="55" y="23" width="30" height="27" rx="5" fill="#ffe6a8"/><path d="M58 40c2-13 20-16 25-5-2 12-19 15-25 5z" fill="#c26a22"/><path d="M62 38c4-6 11-7 15-4" stroke="#f0a24a" stroke-width="3" fill="none" stroke-linecap="round"/>' +
    '<rect x="55" y="54" width="30" height="19" rx="5" fill="#d9f2c9"/><circle cx="63" cy="62" r="5.5" fill="#1d8a56"/><circle cx="70" cy="60" r="5.5" fill="#2ba065"/><circle cx="78" cy="65" r="5" fill="#ff9d1c"/>' },
  chicken: { bg: "#ffd45c", svg:
    '<path d="M66 62l16 18c2-3 8-2 8 3 0 4-3 5-5 5 0 3-2 6-6 5-4-1-5-5-3-7L58 70z" fill="#fff"/>' +
    '<path d="M10 40C10 18 34 6 52 16c20 11 26 34 18 50-12 12-30 8-44 2-10-5-16-15-16-28z" fill="#e58a22"/><path d="M52 16c20 11 26 34 18 50-12 12-30 8-44 2 22-2 38-20 26-52z" fill="#b9601a"/>' +
    '<path d="M22 34c3-8 10-12 17-12M20 46c2 4 5 7 8 8" stroke="#ffc266" stroke-width="5" fill="none" stroke-linecap="round"/><circle cx="46" cy="38" r="3" fill="#ffc266"/><circle cx="38" cy="50" r="3" fill="#ffc266"/><circle cx="58" cy="52" r="3" fill="#e58a22"/>' },
  sushi: { bg: "#8ed1f5", svg:
    '<path d="M6 84h88v7H6z" fill="#8a4a20"/><path d="M6 78h88v7H6z" fill="#b8703a"/>' +
    '<path d="M10 60c0-10 6-14 14-14h36c10 0 14 6 14 14v10c0 6-3 8-8 8H18c-5 0-8-3-8-8z" fill="#fff"/><path d="M56 46h4c10 0 14 6 14 14v10c0 6-3 8-8 8H54c6-8 7-22 2-32z" fill="#dbe6f2"/>' +
    '<path d="M4 54c4-20 22-28 42-26 18 1 32 10 34 28-10-6-22-8-36-8S14 50 4 54z" fill="#ff7a45"/><path d="M18 46c3-6 7-10 12-13M34 45c1-6 4-11 8-15M52 45c-1-6 1-10 4-14" stroke="#ffc9ad" stroke-width="3.5" fill="none" stroke-linecap="round"/>' +
    '<path d="M36 29h12v49H36z" fill="#17352b"/>' +
    '<circle cx="82" cy="65" r="14" fill="#17352b"/><circle cx="82" cy="65" r="10.5" fill="#fff"/><circle cx="82" cy="65" r="5" fill="#ff7a45"/>' },
  tempura: { bg: "#7fd3b2", svg:
    '<path d="M30 50C22 34 22 18 32 8c8 8 14 26 12 42z" fill="#f2a63a"/><path d="M32 8c8 8 14 26 12 42h-6c1-14-1-30-6-42z" fill="#cf7c1c"/><path d="M32 10l-9-7M32 10l3-9" stroke="#e5322d" stroke-width="5" stroke-linecap="round"/>' +
    '<path d="M52 50C48 32 54 16 66 10c6 12 4 28-2 40z" fill="#ffbd55"/><path d="M66 10c6 12 4 28-2 40h-7c6-12 10-26 9-40z" fill="#d98a26"/><path d="M66 12l-3-10M66 12l10-7" stroke="#e5322d" stroke-width="5" stroke-linecap="round"/>' +
    '<circle cx="80" cy="42" r="11" fill="#1d8a56"/>' + artBowl("#2a1840", "#170b26", "#fff") + '<path d="M20 64h54" stroke="#e5322d" stroke-width="4"/>' },
  stonepot: { bg: "#ff8f7a", svg:
    '<path d="M34 24c-5-6 5-9 0-16M50 20c-5-6 5-9 0-16M66 24c-5-6 5-9 0-16" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/>' +
    '<path d="M10 82h80v8H10z" fill="#a8652a"/><path d="M4 48h12v9H4zM84 48h12v9H84z" fill="#2b2536"/>' +
    '<path d="M11 46h78c0 24-12 36-39 36S11 70 11 46z" fill="#4a4258"/><path d="M89 46c0 24-12 36-39 36 16-6 23-18 24-36z" fill="#2b2536"/><ellipse cx="50" cy="46" rx="39" ry="14" fill="#6b627c"/><ellipse cx="50" cy="47" rx="33" ry="10.5" fill="#e0341f"/>' +
    '<ellipse cx="42" cy="46" rx="13" ry="6" fill="#fff"/><circle cx="42" cy="45" r="4.6" fill="#ffb01c"/><path d="M60 42l12 2-2 7-11-2z" fill="#fff6e0"/><path d="M26 50l5 2M54 52l5 1" stroke="#49c07f" stroke-width="4" stroke-linecap="round"/>' },
  curry: { bg: "#ffc02e", svg:
    '<ellipse cx="50" cy="62" rx="47" ry="27" fill="#1c5fa8"/><ellipse cx="50" cy="57" rx="47" ry="27" fill="#3d8fe0"/><ellipse cx="50" cy="57" rx="37" ry="19" fill="#c96a12"/>' +
    '<path d="M14 54c4-24 32-28 40-10 4 10-2 22-12 27-14 1-26-6-28-17z" fill="#fff"/><path d="M54 44c4 10-2 22-12 27-8 0-14-2-19-5 14 0 27-8 31-22z" fill="#e4e0ee"/>' +
    '<path d="M62 60c2-14 22-14 22-2 0 8-8 11-13 8" fill="none" stroke="#ff7a45" stroke-width="8" stroke-linecap="round"/><circle cx="60" cy="69" r="4" fill="#1d8a56"/><path d="M66 38a12 12 0 0122 8z" fill="#8fce3c"/><path d="M69 39a9 9 0 0116 6z" fill="#e4f5b0"/>' },
  wrap: { bg: "#a3dc7f", svg:
    '<g transform="rotate(28 50 50)"><rect x="28" y="4" width="44" height="60" rx="20" fill="#f7d28e"/><path d="M56 4c10 1 16 9 16 20v40H56z" fill="#dda64f"/><path d="M34 12c4-7 28-7 32 0-4 6-28 6-32 0z" fill="#1d8a56"/><circle cx="43" cy="11" r="5" fill="#e5322d"/><circle cx="55" cy="10" r="5" fill="#8a3b1c"/><path d="M38 28h6M50 36h6M40 44h6" stroke="#b9742a" stroke-width="4" stroke-linecap="round"/>' +
    '<path d="M24 48l52-6v44c0 6-4 10-10 10H34c-6 0-10-4-10-10z" fill="#fff"/><path d="M60 44l16-2v44c0 6-4 10-10 10h-8z" fill="#d6dcea"/><path d="M24 60h52M24 74h52" stroke="#e5322d" stroke-width="5"/></g>' },
  burger: { bg: "#9adf8c", svg:
    '<path d="M10 44c2-24 20-34 40-34s38 10 40 34z" fill="#eda03a"/><path d="M50 10c20 0 38 10 40 34H70c0-16-8-28-20-34z" fill="#c9771e"/><path d="M30 24l5-2M46 18h5M42 32l5-1M60 26l5 2" stroke="#fff2cf" stroke-width="4" stroke-linecap="round"/>' +
    '<path d="M6 46h88c0 9-9 10-13 5-5 7-13 7-18 0-5 7-14 7-19 0-5 7-14 7-19 0-6 6-19 5-19-5z" fill="#35a85e"/><path d="M12 56h76v6H12z" fill="#e5322d"/><rect x="9" y="61" width="82" height="13" rx="6.5" fill="#7a3417"/><path d="M14 60h70L64 72z" fill="#ffd02e"/>' +
    '<path d="M12 76h76c0 10-6 15-14 15H26c-8 0-14-5-14-15z" fill="#eda03a"/><path d="M68 76h20c0 10-6 15-14 15H60c6-3 8-9 8-15z" fill="#c9771e"/>' },
  steak: { bg: "#ffb58a", svg:
    '<circle cx="50" cy="54" r="43" fill="#d7dfee"/><circle cx="50" cy="50" r="43" fill="#fff"/><circle cx="50" cy="50" r="32" fill="#eef2fa"/>' +
    '<path d="M20 50c0-18 18-24 32-18 16 6 26 8 26 20 0 14-14 22-32 20-16-1-26-8-26-22z" fill="#7a2c18"/><path d="M24 47c1-13 15-18 27-13 15 6 23 7 23 16 0 11-13 17-28 15-14-1-22-6-22-18z" fill="#a8442a"/><path d="M32 42l12 18M44 38l13 22M57 41l10 15" stroke="#5e1f10" stroke-width="4" stroke-linecap="round"/><rect x="42" y="42" width="13" height="10" rx="2" fill="#ffe07a"/><path d="M68 74l9-5M64 80l10-4" stroke="#2ba065" stroke-width="5" stroke-linecap="round"/>' },
  boba: { bg: "#ffb3c4", svg: artCup("#d99a5b", "#b87439", "#3b1a12") },
  matcha: { bg: "#d6ec8f", svg: artCup("#5fae4c", "#3f8a37", "#2a1840") },
  ice: { bg: "#8ed1f5", svg:
    '<path d="M20 52C18 32 34 26 36 18c8-14 22-10 26 2 6 8 20 14 18 32z" fill="#fff"/><path d="M62 20c6 8 20 14 18 32H62c4-10 5-22 0-32z" fill="#cfe4f7"/>' +
    '<rect x="26" y="38" width="13" height="13" rx="2" fill="#ffb01c"/><rect x="42" y="32" width="13" height="13" rx="2" fill="#ffc94d"/><rect x="56" y="40" width="13" height="13" rx="2" fill="#ff9d1c"/><path d="M36 20c4 6 10 2 14 8 4-6 8-2 12-8-2-12-20-15-26 0z" fill="#ff7a94"/>' +
    '<path d="M12 52h76c-2 18-14 26-30 27v6h12v6H30v-6h12v-6c-16-1-28-9-30-27z" fill="#ff5d7d"/><path d="M88 52c-2 18-14 26-30 27v6h12v6H52V79c14-4 20-14 21-27z" fill="#d63a5e"/>' },
  cake: { bg: "#c5b4fa", svg:
    '<ellipse cx="50" cy="84" rx="44" ry="9" fill="#fff"/><path d="M12 46l70-12v44L12 82z" fill="#ffe3a3"/><path d="M12 46L62 16c12 0 20 8 20 18z" fill="#fff"/><path d="M12 46l70-12v10L12 56z" fill="#ff8fa6"/><path d="M12 66l70-7v6l-70 7z" fill="#ff5d7d"/>' +
    '<path d="M50 12c8-8 22-2 18 10-3 8-10 10-14 10-5-6-8-13-4-20z" fill="#e5322d"/><path d="M50 12c4 0 6 2 8 4 2-3 5-4 9-3-3-7-12-9-17-1z" fill="#1d8a56"/>' },
  fish: { bg: "#ffd45c", svg: artFish("#3d8fe0", "#1c5fa8", "#ff7a45") },
  taiyaki: { bg: "#ff9db0", svg: artFish("#eda03a", "#b9671a", "#c9771e") },
  grill: { bg: "#ff9d6b", svg:
    '<path d="M22 72h56l-6 20H28z" fill="#4a4258"/><ellipse cx="50" cy="56" rx="46" ry="26" fill="#2b2536"/><ellipse cx="50" cy="51" rx="46" ry="26" fill="#6b627c"/><ellipse cx="50" cy="51" rx="39" ry="20" fill="#e5322d"/>' +
    '<path d="M16 42h68M11 51h78M16 60h68M26 34v34M42 31v40M58 31v40M74 34v34" stroke="#2b2536" stroke-width="3"/>' +
    '<path d="M22 44c8-8 22-7 26 0-4 8-20 10-26 0z" fill="#ff9d9d"/><path d="M27 44c5-3 11-3 15 0" stroke="#fff" stroke-width="3" fill="none"/><path d="M52 56c6-9 24-9 28 0-5 8-22 10-28 0z" fill="#b04a2a"/><path d="M58 56c5-3 11-3 16 0" stroke="#ffb58a" stroke-width="3" fill="none"/><circle cx="62" cy="41" r="7" fill="#fff0cf"/><path d="M28 60l14 3" stroke="#49b27c" stroke-width="6" stroke-linecap="round"/>' },
  cocktail: { bg: "#8fdcc0", svg:
    '<path d="M46 60h8v28h-8z" fill="#fff"/><ellipse cx="50" cy="90" rx="24" ry="5" fill="#fff"/><path d="M8 18h84L50 64z" fill="#fff"/><path d="M19 26h62L50 59z" fill="#ff5d7d"/><path d="M50 26h31L50 59z" fill="#d63a5e"/>' +
    '<path d="M70 4L48 44" stroke="#2a1840" stroke-width="3.5" stroke-linecap="round"/><circle cx="58" cy="28" r="7" fill="#ffd02e"/><circle cx="80" cy="18" r="13" fill="#ff9d1c"/><circle cx="80" cy="18" r="9" fill="#ffd98a"/>' },
};

// First match wins, so the specific dishes come before the broad cuisines.
var ART_RULES = [
  [/麻辣烫/, "malatang"], [/火锅/, "hotpot"], [/抹茶/, "matcha"], [/奶茶/, "boba"], [/雪花冰|刨冰/, "ice"],
  [/鲷鱼烧/, "taiyaki"], [/酒吧 \/ 甜品/, "cocktail"], [/蛋糕|咖啡/, "cake"], [/酸菜鱼|秘鲁/, "fish"], [/烤肉饭/, "bento"],
  [/烤肉/, "grill"], [/烤串|烧烤串/, "skewers"], [/汉堡/, "burger"], [/炸鸡|京菜/, "chicken"], [/天妇罗/, "tempura"],
  [/乌冬|拉面|Pho|米粉|面食|牛肉面|西北菜/, "noodles"], [/寿司|日料/, "sushi"], [/豆腐|韩/, "stonepot"], [/泰/, "curry"],
  [/小笼包|早茶|江浙/, "dumpling"], [/川菜|湘菜/, "chili"], [/墨西哥|小吃|Gyro/, "wrap"], [/西餐|美式/, "steak"],
];
// Places better known for something else than their tag says
var ART_BY_ID = { rondo: "curry", "tamari-bar": "curry" };

function artKey(r) {
  if (ART_BY_ID[r.id]) return ART_BY_ID[r.id];
  var tags = r.tags.join(" ");
  var rule = ART_RULES.filter(function (x) { return x[0].test(tags); })[0];
  return rule ? rule[1] : "bento";
}
function artSVG(key) {
  return '<svg class="art" viewBox="0 0 100 100" aria-hidden="true" focusable="false">' + ART[key].svg + "</svg>";
}

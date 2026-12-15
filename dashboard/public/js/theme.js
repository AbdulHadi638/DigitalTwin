// Visual theme - dark graphite + deep navy + deep green. Injected from JavaScript.
export const C = {
  bg: "#0d0f13", side: "#0b0d11", panel: "#151920", panel2: "#1a1f27", border: "#252b35", border2: "#2f3744",
  text: "#d5dbe3", muted: "#8792a0", dim: "#5d6673",
  blue: "#2c63a8", blueHi: "#4a8ee0", blueBg: "rgba(44,99,168,.14)",
  green: "#23804f", greenHi: "#3fbf7f", greenBg: "rgba(35,128,79,.16)",
  amber: "#c9962e", red: "#c84c47", redBg: "rgba(200,76,71,.14)", violet: "#7a68c4", teal: "#3c9aa0",
};

export function injectTheme() {
  const css = `
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:${C.bg};color:${C.text};font:13px/1.45 "Segoe UI",Inter,system-ui,sans-serif}
  a{color:${C.blueHi};text-decoration:none}
  ::-webkit-scrollbar{width:9px;height:9px}::-webkit-scrollbar-thumb{background:#2a313c;border-radius:6px}
  ::-webkit-scrollbar-track{background:transparent}
  .app{display:grid;grid-template-columns:228px 1fr 310px;height:100vh;overflow:hidden}
  .app.norail{grid-template-columns:228px 1fr 0}
  /* sidebar */
  .side{background:${C.side};border-right:1px solid ${C.border};display:flex;flex-direction:column;overflow-y:auto}
  .brand{padding:18px 18px 14px;border-bottom:1px solid ${C.border}}
  .brand .logo{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px;letter-spacing:.3px}
  .brand .logo i{width:30px;height:30px;border-radius:8px;display:grid;place-items:center;font-style:normal;
     background:linear-gradient(135deg,${C.blue},${C.green});color:#fff;font-size:15px}
  .brand small{display:block;color:${C.muted};margin-top:6px;font-size:11px;line-height:1.35}
  .nav{padding:10px 8px;flex:1}
  .nav .sec{color:${C.dim};font-size:10px;letter-spacing:1.2px;text-transform:uppercase;margin:14px 10px 6px}
  .nav a{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:7px;color:${C.muted};margin:1px 0;transition:.15s}
  .nav a span.ic{width:18px;text-align:center;opacity:.9}
  .nav a:hover{background:${C.panel};color:${C.text}}
  .nav a.on{background:linear-gradient(90deg,${C.blueBg},transparent);color:#fff;box-shadow:inset 2px 0 0 ${C.blueHi}}
  .nav a .cnt{margin-left:auto;font-size:10px;background:${C.redBg};color:#f08a85;border-radius:9px;padding:0 6px}
  .sidefoot{padding:12px 16px;border-top:1px solid ${C.border};color:${C.dim};font-size:11px}
  /* main */
  .main{display:flex;flex-direction:column;overflow:hidden}
  .top{display:flex;align-items:center;gap:14px;padding:12px 20px;border-bottom:1px solid ${C.border};background:${C.bg}}
  .top h1{font-size:17px;margin:0;font-weight:650}
  .top .sub{color:${C.muted};font-size:12px}
  .pills{display:flex;gap:6px;margin-left:8px;flex-wrap:wrap}
  .pill{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:20px;background:${C.panel};
     border:1px solid ${C.border};font-size:11px;color:${C.muted}}
  .dot{width:7px;height:7px;border-radius:50%;background:${C.dim};display:inline-block}
  .dot.ok{background:${C.greenHi};box-shadow:0 0 8px ${C.greenHi}}.dot.bad{background:${C.red}}.dot.warn{background:${C.amber}}
  .pot{margin-left:auto;display:flex;align-items:center;gap:10px;background:${C.panel};border:1px solid ${C.border};
     border-radius:10px;padding:6px 12px}
  .pot label{font-size:10px;color:${C.muted};text-transform:uppercase;letter-spacing:1px}
  .pot b{font-variant-numeric:tabular-nums;min-width:62px;display:inline-block}
  .pot .val2{color:${C.greenHi};font-size:11px;min-width:88px;font-variant-numeric:tabular-nums}
  input[type=range]{-webkit-appearance:none;width:150px;height:4px;border-radius:3px;
     background:linear-gradient(90deg,${C.blue},${C.green});outline:none}
  input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:15px;height:15px;border-radius:50%;
     background:#e8eef5;border:3px solid ${C.blue};cursor:pointer}
  .content{flex:1;overflow-y:auto;padding:18px 20px 40px}
  /* rail */
  .rail{border-left:1px solid ${C.border};background:${C.side};display:flex;flex-direction:column;overflow:hidden}
  .rail h3{margin:0;padding:15px 16px;font-size:12px;letter-spacing:1px;text-transform:uppercase;color:${C.muted};
     border-bottom:1px solid ${C.border};display:flex;justify-content:space-between}
  .feed{overflow-y:auto;flex:1;padding:6px 10px}
  .ev{padding:8px 8px 8px 12px;border-left:2px solid ${C.border2};margin:6px 0;border-radius:0 6px 6px 0;background:${C.panel};
     animation:slidein .35s ease}
  .ev .t{color:${C.dim};font-size:10px;display:flex;justify-content:space-between}
  .ev .m{font-size:12px;margin-top:2px;word-break:break-word}
  .ev.success{border-color:${C.greenHi}}.ev.warning{border-color:${C.amber}}.ev.critical{border-color:${C.red};background:${C.redBg}}
  .ev.info{border-color:${C.blueHi}}
  @keyframes slidein{from{opacity:0;transform:translateX(12px)}to{opacity:1;transform:none}}
  /* grid + cards */
  .grid{display:grid;gap:14px}
  .g2{grid-template-columns:repeat(2,minmax(0,1fr))}.g3{grid-template-columns:repeat(3,minmax(0,1fr))}
  .g4{grid-template-columns:repeat(4,minmax(0,1fr))}.g6{grid-template-columns:repeat(6,minmax(0,1fr))}
  .span2{grid-column:span 2}.span3{grid-column:span 3}.span4{grid-column:1/-1}
  @media(max-width:1500px){.g6{grid-template-columns:repeat(3,1fr)}.app{grid-template-columns:210px 1fr 0}.rail{display:none}}
  @media(max-width:1100px){.g4,.g3{grid-template-columns:repeat(2,1fr)}.g2{grid-template-columns:1fr}}
  .card{background:${C.panel};border:1px solid ${C.border};border-radius:12px;padding:14px 16px;min-width:0}
  .card h2{font-size:12px;margin:0 0 10px;color:${C.muted};font-weight:600;letter-spacing:.8px;text-transform:uppercase;
     display:flex;align-items:center;gap:8px}
  .card h2 .r{margin-left:auto;text-transform:none;letter-spacing:0}
  .kpi .v{font-size:25px;font-weight:650;font-variant-numeric:tabular-nums;margin-top:2px}
  .kpi .l{color:${C.muted};font-size:11px;text-transform:uppercase;letter-spacing:.8px}
  .kpi .s{color:${C.dim};font-size:11px;margin-top:3px}
  .kpi{position:relative;overflow:hidden}
  .kpi:after{content:"";position:absolute;right:-30px;top:-30px;width:90px;height:90px;border-radius:50%;
     background:radial-gradient(${C.blueBg},transparent 70%)}
  .kpi.g:after{background:radial-gradient(${C.greenBg},transparent 70%)}.kpi.r:after{background:radial-gradient(${C.redBg},transparent 70%)}
  .muted{color:${C.muted}}.dim{color:${C.dim}}.ok{color:${C.greenHi}}.bad{color:#ef7a74}.warn{color:${C.amber}}.blue{color:${C.blueHi}}
  .mono{font-family:Consolas,"Cascadia Mono",monospace;font-size:11.5px}
  .chartbox{position:relative;height:210px}.chartbox.tall{height:290px}.chartbox.short{height:150px}
  /* buttons */
  .btn{background:${C.panel2};color:${C.text};border:1px solid ${C.border2};border-radius:8px;padding:7px 13px;cursor:pointer;
     font:inherit;font-size:12px;transition:.15s;display:inline-flex;align-items:center;gap:6px}
  .btn:hover{border-color:${C.blueHi};background:#1f2631}
  .btn.p{background:linear-gradient(180deg,${C.blue},#244f87);border-color:#356fb8;color:#fff}
  .btn.gr{background:linear-gradient(180deg,${C.green},#1b663f);border-color:#2a9a5f;color:#fff}
  .btn.d{background:${C.redBg};border-color:#7a3431;color:#f2a19c}
  .btn:disabled{opacity:.5;cursor:wait}
  .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
  .badge{display:inline-block;padding:1px 8px;border-radius:10px;font-size:10.5px;font-weight:600;letter-spacing:.3px}
  .badge.ok{background:${C.greenBg};color:${C.greenHi}}.badge.bad{background:${C.redBg};color:#f08a85}
  .badge.warn{background:rgba(201,150,46,.15);color:${C.amber}}.badge.info{background:${C.blueBg};color:${C.blueHi}}
  .badge.n{background:#232934;color:${C.muted}}
  /* tables */
  table{width:100%;border-collapse:collapse;font-size:12px}
  th{text-align:left;color:${C.muted};font-weight:600;font-size:10.5px;letter-spacing:.6px;text-transform:uppercase;
     padding:7px 8px;border-bottom:1px solid ${C.border2};position:sticky;top:0;background:${C.panel}}
  td{padding:6px 8px;border-bottom:1px solid ${C.border};font-variant-numeric:tabular-nums;vertical-align:top}
  tr:hover td{background:#181d25}
  tr.click{cursor:pointer}
  .tablewrap{max-height:420px;overflow:auto}
  .hash{font-family:Consolas,monospace;font-size:11px;color:${C.blueHi}}
  /* misc */
  .kv{display:grid;grid-template-columns:auto 1fr;gap:5px 14px;font-size:12px}.kv div:nth-child(odd){color:${C.muted}}
  .note{background:${C.panel2};border:1px solid ${C.border};border-left:3px solid ${C.blueHi};padding:9px 12px;border-radius:6px;
     color:${C.muted};font-size:12px}
  .note.g{border-left-color:${C.greenHi}}.note.a{border-left-color:${C.amber}}
  .gallery{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
  .gallery figure{margin:0;background:${C.panel};border:1px solid ${C.border};border-radius:12px;padding:10px;cursor:zoom-in}
  .gallery img{width:100%;border-radius:6px;display:block}
  .gallery figcaption{color:${C.muted};font-size:11.5px;margin-top:7px}.gallery figcaption b{color:${C.text};display:block}
  .modal{position:fixed;inset:0;background:rgba(5,7,10,.82);display:grid;place-items:center;z-index:50;padding:30px}
  .modal .box{background:${C.panel};border:1px solid ${C.border2};border-radius:14px;padding:18px;max-width:1200px;max-height:92vh;
     overflow:auto;width:100%}
  .modal img{max-width:100%}
  .toast{position:fixed;bottom:20px;left:50%;transform:translateX(-50%);background:${C.panel2};border:1px solid ${C.border2};
     padding:10px 18px;border-radius:10px;z-index:60;animation:slidein .3s}
  details summary{cursor:pointer;color:${C.blueHi};font-size:11.5px;margin:4px 0}
  pre{background:#0f1217;border:1px solid ${C.border};border-radius:8px;padding:10px;overflow:auto;font-size:11px;max-height:360px;margin:6px 0}
  .stage{display:flex;align-items:stretch;gap:0;overflow-x:auto;padding:4px 0}
  .stage .st{flex:1;min-width:120px;background:${C.panel2};border:1px solid ${C.border};border-radius:10px;padding:10px;position:relative;
     transition:.25s;text-align:center}
  .stage .st b{display:block;font-size:12px}.stage .st small{color:${C.dim};font-size:10.5px}
  .stage .ar{align-self:center;color:${C.dim};padding:0 6px;font-size:16px}
  .stage .st.lit{border-color:${C.greenHi};box-shadow:0 0 0 1px ${C.greenHi} inset,0 0 18px rgba(63,191,127,.25)}
  .stage .st.off{opacity:.45}
  .chainviz{display:flex;gap:0;overflow-x:auto;padding:8px 2px 12px;align-items:center}
  .blk{min-width:150px;background:${C.panel2};border:1px solid ${C.border2};border-radius:10px;padding:9px 10px;cursor:pointer;transition:.2s}
  .blk:hover{border-color:${C.blueHi}}.blk.sel{border-color:${C.greenHi}}
  .blk .id{font-weight:700}.blk .h{font-family:Consolas,monospace;font-size:10px;color:${C.muted};margin-top:3px}
  .link{color:${C.green};padding:0 4px;font-size:18px}
  .verifygrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(40px,1fr));gap:6px}
  .vcell{height:38px;border-radius:7px;display:grid;place-items:center;font-size:11px;font-weight:700;cursor:pointer}
  .vcell.OK{background:${C.greenBg};color:${C.greenHi};border:1px solid #23683f}.vcell.FAIL{background:${C.redBg};color:#f08a85;border:1px solid #7a3431;animation:pulse 1.2s infinite}
  .vcell.PENDING{background:#232934;color:${C.muted};border:1px solid ${C.border2}}
  @keyframes pulse{50%{box-shadow:0 0 14px rgba(200,76,71,.6)}}
  .attack{border-left:3px solid ${C.border2}}.attack.pass{border-left-color:${C.greenHi}}.attack.fail{border-left-color:${C.red}}
  .big{font-size:34px;font-weight:700}
  /* twin svg */
  .twin text{font-family:"Segoe UI",sans-serif}
  .flow{stroke-dasharray:6 8;animation:flow 1s linear infinite}
  @keyframes flow{to{stroke-dashoffset:-28}}
  .glow{filter:drop-shadow(0 0 6px currentColor)}
  .blink{animation:blink 1s infinite}@keyframes blink{50%{opacity:.25}}
  .gauge{height:8px;border-radius:5px;background:#232934;overflow:hidden}.gauge i{display:block;height:100%;
     background:linear-gradient(90deg,${C.green},${C.amber},${C.red});transition:width .4s}
  select,input[type=text],input[type=number]{background:${C.panel2};border:1px solid ${C.border2};color:${C.text};border-radius:7px;padding:6px 8px;font:inherit}
  `;
  const s = document.createElement("style");
  s.textContent = css;
  document.head.appendChild(s);
}

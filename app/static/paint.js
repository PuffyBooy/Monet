/** Kleine Gemälde aus Pinselstrichen, am Gerät gemalt. Gleiche Startzahl, gleiches Bild. */
/** Bild des Tages: Sonnenaufgang im Hafen (up), Segelboot im Regen (down) oder Seerosenteich (flat). */
export function paintDay(cv,mood){
 const W=cv.width,H=cv.height,x=cv.getContext("2d");let s=mood==="up"?11:mood==="down"?23:37;const r=()=>(s=s*16807%2147483647)/2147483647;
 const P={up:{sky:[[204,46,58],[24,82,70],[38,88,72],[262,34,66]],sea:[[188,52,34],[200,48,42],[176,50,46],[28,80,62]],hz:.46},
  down:{sky:[[222,30,30],[232,26,40],[250,22,46],[208,30,52]],sea:[[214,40,20],[226,34,28],[198,38,34],[244,24,44]],hz:.4},
  flat:{sky:[[164,24,62],[190,26,70],[280,22,74],[84,26,64]],sea:[[168,36,32],[150,30,38],[196,32,46],[270,28,58]],hz:.26}}[mood];
 const hz=P.hz*H,dab=(X,Y,w,h,c,a,rot)=>{x.save();x.translate(X,Y);x.rotate(rot||0);x.globalAlpha=a;x.fillStyle="hsl("+(c[0]+r()*14-7)+" "+c[1]+"% "+(c[2]+r()*12-6)+"%)";x.beginPath();x.ellipse(0,0,w,h,0,0,7);x.fill();x.restore()};
 const pick=a=>a[Math.floor(r()*a.length)];
 x.globalAlpha=1;x.fillStyle="hsl("+P.sky[0].join(" ").replace(/ (\d+) (\d+)$/," $1% $2%")+")";x.fillRect(0,0,W,hz);x.fillStyle="hsl("+P.sea[0].join(" ").replace(/ (\d+) (\d+)$/," $1% $2%")+")";x.fillRect(0,hz,W,H-hz);
 for(let i=0;i<1100;i++){const y=r()*hz,k=y/hz,c=mood==="up"?(k>.45+r()*.4?pick(P.sky.slice(1,3)):pick([P.sky[0],P.sky[3]])):pick(P.sky);dab(r()*W,y,W*(.02+r()*.05),H*.006+r()*H*.006,c,.5,(r()-.5)*(mood==="down"?1.1:.4)-(mood==="down"?.5:0))}
 for(let i=0;i<60;i++){const X=r()*W,h=H*(.012+r()*.05)*(1+Math.sin(X/W*9));dab(X,hz-h*.4,W*.03,h,[P.sea[0][0]+12,24,mood==="down"?22:mood==="up"?46:42],.42,0)}
 for(let i=0;i<1500;i++){const y=hz+r()*(H-hz),k=(y-hz)/(H-hz);dab(r()*W,y,W*(.015+k*.05)*(.5+r()),H*.003+k*H*.007,pick(P.sea),.55,(r()-.5)*.12)}
 if(mood==="up"){const X=W*.68,Y=hz*.6;x.globalAlpha=1;x.fillStyle="#ff6a3c";x.beginPath();x.arc(X,Y,W*.052,0,7);x.fill();for(let i=0;i<70;i++){const k=Math.pow(r(),1.2);dab(X+(r()-.5)*W*(.05+k*.16),hz+k*(H-hz)*.8,W*(.015+r()*.035),H*.0045,[16+r()*14,92,64],.8,0)}
  for(const[bx,by,z]of[[.3,.6,1],[.16,.53,.55]]){const X=bx*W,Y=by*H,u=W*.075*z;x.globalAlpha=.9;x.fillStyle="#17323d";x.beginPath();x.moveTo(X-u,Y-u*.12);x.quadraticCurveTo(X,Y+u*.5,X+u,Y-u*.16);x.quadraticCurveTo(X,Y+u*.08,X-u,Y-u*.12);x.fill();x.fillRect(X-u*.1,Y-u*.75,u*.2,u*.8);x.beginPath();x.arc(X,Y-u*.85,u*.13,0,7);x.fill();x.lineWidth=u*.06;x.strokeStyle="#17323d";x.beginPath();x.moveTo(X+u*.1,Y-u*.5);x.lineTo(X+u*.75,Y+u*.35);x.stroke();for(let i=0;i<9;i++)dab(X+(r()-.5)*u,Y+u*(.3+i*.12),u*(.7-i*.06),H*.003,[196,40,20],.55,0)}}
 if(mood==="down"){for(let i=0;i<260;i++){const X=r()*W,Y=r()*H*.8;x.globalAlpha=.1+r()*.2;x.strokeStyle="#cfd8ee";x.lineWidth=W*.0025;x.beginPath();x.moveTo(X,Y);x.lineTo(X-W*.02,Y+H*.05);x.stroke()}
  for(let j=0;j<7;j++)for(let i=0;i<46;i++){const X=i/45*W,Y=hz+(j+.6)*(H-hz)/8+Math.sin(i*.42+j*2)*H*.012;dab(X,Y,W*.02,H*.0035,[210,34,68],.42,Math.cos(i*.42+j*2)*.3)}
  const X=W*.36,Y=hz+H*.045,u=W*.12;x.globalAlpha=.95;x.fillStyle="#10151f";x.beginPath();x.moveTo(X-u,Y-u*.25);x.quadraticCurveTo(X-u*.1,Y+u*.5,X+u,Y-u*.4);x.quadraticCurveTo(X,Y,X-u,Y-u*.25);x.fill();x.fillStyle="#d9d3c6";x.beginPath();x.moveTo(X+u*.1,Y-u*1.7);x.quadraticCurveTo(X+u*.85,Y-u*.9,X+u*.7,Y-u*.42);x.lineTo(X+u*.08,Y-u*.2);x.fill();x.strokeStyle="#10151f";x.lineWidth=u*.06;x.beginPath();x.moveTo(X,Y);x.lineTo(X+u*.1,Y-u*1.75);x.stroke()}
 if(mood==="flat"){for(let i=0;i<220;i++){const X=r()*W;dab(X,hz*r()*1.5,W*.006,H*.05*(.4+r()),[96+r()*40,34,38+r()*20],.5,(r()-.5)*.3)}
  x.globalAlpha=.95;x.lineCap="round";const y0=H*.4;for(const[o,c,w]of[[0,"#2f5f58",.022],[-.012,"#7fb7a2",.009]]){x.strokeStyle=c;x.lineWidth=W*w;for(const u of[0,-.085]){x.beginPath();x.moveTo(-W*.05,y0+(u+o)*H);x.quadraticCurveTo(W*.5,y0+(u+o-.24)*H,W*1.05,y0+(u+o)*H);x.stroke()}x.lineWidth=W*w*.6;for(let i=0;i<=12;i++){const t=i/12,X=-W*.05+t*W*1.1,Y=y0-.48*t*(1-t)*H;x.beginPath();x.moveTo(X,Y);x.lineTo(X,Y-.085*H);x.stroke()}}
  for(let i=0;i<24;i++){const X=r()*W,Y=H*(.52+r()*.44),u=W*(.03+(Y/H-.45)*.11);for(let k=0;k<5;k++)dab(X+(r()-.5)*u*.5,Y+(r()-.5)*u*.12,u,u*.24,[128+r()*24,34,40+r()*14],.8,0);if(i%2){for(let k=0;k<5;k++)dab(X+(k-2)*u*.13,Y-u*.2,u*.09,u*.22,[336,62,82],.95,(k-2)*.35)}}}
}

/** Bild der Woche: eine Pappel je Handelstag am Fluss. trees: {x, tall, pct}, x und bank als Anteil des Bildes, tall von 0 bis 1. top ist die Höhe der höchsten Krone. */
export function paintWeek(cv, mood, trees, bank, top) {
  const W = cv.width, H = cv.height, x = cv.getContext("2d"), u = Math.min(W / 780, 1.3); let s = 29; const r = () => (s = s * 16807 % 2147483647) / 2147483647;
  const pick = a => a[Math.floor(r() * a.length)], ground = bank * H;
  const dab = (X, Y, w, h, c, a, turn) => { x.save(); x.translate(X, Y); x.rotate(turn || 0); x.globalAlpha = a; x.fillStyle = `hsl(${c[0] + r() * 14 - 7} ${c[1]}% ${c[2] + r() * 12 - 6}%)`; x.beginPath(); x.ellipse(0, 0, w, h, 0, 0, 7); x.fill(); x.restore(); };
  const { sky, low, water } = { up: { sky: [[206, 52, 58], [214, 46, 66], [196, 44, 70]], low: [[34, 84, 74], [18, 76, 74], [340, 48, 78]], water: [[200, 46, 36], [190, 42, 42], [210, 44, 32], [28, 60, 58]] },
    down: { sky: [[224, 24, 34], [236, 22, 42], [214, 24, 48]], low: [[250, 18, 54], [220, 20, 58], [280, 16, 52]], water: [[216, 34, 22], [226, 28, 28], [204, 30, 32]] },
    flat: { sky: [[188, 26, 62], [204, 28, 68], [172, 22, 66]], low: [[44, 40, 76], [320, 22, 76], [180, 22, 72]], water: [[176, 34, 32], [190, 32, 36], [160, 28, 38]] } }[mood];
  const fill = (c, y, h) => { x.globalAlpha = 1; x.fillStyle = `hsl(${c[0]} ${c[1]}% ${c[2]}%)`; x.fillRect(0, y, W, h); };
  fill(sky[0], 0, ground); fill(water[0], ground, H - ground);
  const many = Math.min(2, W / 780);
  for (let i = 0; i < 1000 * many; i++) { const y = r() * ground, k = y / ground; dab(r() * W, y, u * (16 + r() * 34), u * (5 + r() * 6), pick(k > .35 + r() * .5 ? low : sky), .5, (r() - .5) * .5 - (mood === "down" ? .4 : 0)); }
  for (let i = 0; i < 1100 * many; i++) { const k = r(); dab(r() * W, ground + k * (H - ground), u * (12 + r() * 34), u * (2.5 + k * 5), pick(water), .55, (r() - .5) * .1); }
  for (let i = 0; i < 130 * many; i++) { const X = r() * W; dab(X, ground - u * (6 + r() * (16 + 14 * Math.sin(X / W * 8))), u * (12 + r() * 16), u * 9, [mood === "down" ? 214 : 170, 22, mood === "down" ? 28 : 44], .45); }
  for (const t of trees) {
    const good = t.pct > .05, bad = t.pct < -.05, leaves = good ? [[44, 82, 56], [62, 58, 48], [32, 84, 58], [96, 40, 40]] : bad ? [[222, 28, 34], [250, 22, 42], [204, 28, 40], [280, 18, 38]] : [[130, 24, 42], [96, 24, 48], [160, 22, 44]];
    const X = t.x * W, tall = (ground - top * H) * (.16 + .84 * t.tall), wide = Math.min(u * 27, W / trees.length * .17), sway = k => Math.sin(k * 5 + t.x * 9) * u * 3;
    x.globalAlpha = .9; x.strokeStyle = "#2a2430"; x.lineWidth = u * 4; x.lineCap = "round"; x.beginPath(); x.moveTo(X, ground); x.lineTo(X + sway(.5), ground - tall * .5); x.stroke();
    for (let i = 0; i < 90 + tall / u * .55; i++) {
      const k = .1 + r() * .9, w = wide * Math.sin(Math.PI * Math.min(1, (1.04 - k) * .78 + .1)) * (.45 + .55 * Math.min(1, k * 4)), side = r() * 2 - 1, c = pick(leaves);
      dab(X + sway(k) + side * w, ground - k * tall, u * (3 + r() * 4), u * (6 + r() * 6), [c[0], c[1], c[2] + side * 9], .82, side * .5);
      if (i % 2) dab(X + sway(k) + side * w * 1.15, ground + u * 8 + k * Math.min(tall * .7, H - ground), u * (8 + r() * 9), u * 2.6, [c[0], c[1] * .8, c[2] * .82], .42 * (1.1 - k * .6));
    }
  }
  for (let i = 0; i < 200 * many; i++) dab(r() * W, ground + (r() - .35) * u * 11, u * (8 + r() * 14), u * 4, mood === "down" ? [170, 22, 22 + r() * 10] : [96, 38, 28 + r() * 16], .8, (r() - .5) * .3);
}

/** Meer für die Regatta. */
export function paintSea(cv) {
  const W = cv.width, H = cv.height, x = cv.getContext("2d"); let s = 13; const r = () => (s = s * 16807 % 2147483647) / 2147483647;
  const dab = (X, Y, w, h, c, a, turn) => { x.save(); x.translate(X * W, Y * H); x.rotate(turn || 0); x.globalAlpha = a; x.fillStyle = `hsl(${c[0] + r() * 16 - 8} ${c[1]}% ${c[2] + r() * 14 - 7}%)`; x.beginPath(); x.ellipse(0, 0, w * W, h * W, 0, 0, 7); x.fill(); x.restore(); };
  const field = (y0, y1, colors, n, w) => { x.globalAlpha = 1; x.fillStyle = `hsl(${colors[0][0]} ${colors[0][1]}% ${colors[0][2]}%)`; x.fillRect(0, y0 * H, W, (y1 - y0) * H + 1); for (let i = 0; i < n; i++) dab(r(), y0 + r() * (y1 - y0), w * (.6 + r()), w * .28, colors[Math.floor(r() * colors.length)], .6, (r() - .5) * .4); };
  field(0, .16, [[200, 44, 66], [30, 60, 80], [210, 40, 74], [262, 28, 74]], 240, .07);
  for (let i = 0; i < 40; i++) dab(r(), .155, .05, .02 + r() * .02, [205, 26, 48], .5);
  field(.16, 1, [[196, 52, 30], [186, 48, 36], [204, 50, 40], [176, 44, 44]], 1100, .05);
  for (let i = 0; i < 150; i++) dab(r(), .2 + r() * .78, .03, .004, [180, 40, 74], .5);
}

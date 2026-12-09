// =============================================================================
// Pump code from "pancake_robot_control (1).html"
// Every line below is copied unchanged from that file; the line number is in
// the comment above each piece. Comments marked >> are explanations added here.
//
// Signal path when the pump turns on:
//   Pump switch (button) -> "P1" -> "G1 F1200" + "M3 S1000" -> USB serial
//   -> GRBL on the Uno -> PWM on pin D11 (CNC shield Z+ header) -> L298N ENA
//   -> L298N OUT1/OUT2 -> pump motor (12 V)
// =============================================================================


// ---- 1. The pump's starting state ----------------------------------------------
// line 134
const st={x:0,y:0,vx:0,vy:0,pump:true,motors:true,speed:20,acc:300,stepMM:10,real:null,trail:[],queue:[],move:null,stopReq:false};
// >> pump:true means the page starts with the pump switch ON. As soon as GRBL
// >> answers, the page switches the pump on (see section 6).


// ---- 2. The pump switch on the page ---------------------------------------------
// lines 117-118 (HTML)
//   <div class="pump"><div><h2 style="margin:0">Pump (L298N, full power)</h2> ... </div>
//   <button class="sw" id="pump" role="switch" aria-checked="true" aria-label="Pump"></button></div>

// line 310
$('pump').onclick=e=>{st.pump=!st.pump;e.currentTarget.setAttribute('aria-checked',st.pump);send(st.pump?'P1':'P0')};
// >> Each click flips st.pump, redraws the switch (aria-checked drives the CSS),
// >> and sends the page's own short command: "P1" = pump on, "P0" = pump off.


// ---- 3. Translating P1 / P0 into G-code for GRBL ---------------------------------
// line 225 onwards: function toGrbl(cmd) { ... }   (only the pump line is shown)
// line 235
  if(C==='P') return n[0]?['G1 F'+Math.round(st.speed*60),'M3 S1000']:['M5'];
// >> P1 (n[0] = 1) becomes two G-code lines:
// >>   "G1 F1200"  makes G1 (straight-line feed move) the active motion mode, at the
// >>               page speed in mm/min (20 mm/s x 60 = 1200). No X/Y is given, so
// >>               nothing moves. It matters because in GRBL's laser mode ($32=1)
// >>               the spindle/pump output is held off while the mode is G0.
// >>   "M3 S1000"  spindle on (clockwise) at S = 1000. With $30=1000 that is the
// >>               top of the range, so 100% duty on pin D11 = full pump power.
// >> P0 (n[0] = 0) becomes "M5": spindle off, D11 low, pump stops.
//
// line 231 (lets you type real M-codes yourself in the console)
  if(C==='M'&&n.length<2) return [cmd];   // real M-codes such as M3 S1000, M5
// >> Typing "M3 S500" in the console sends it unchanged: about half power.


// ---- 4. Queueing: one line at a time, waiting for GRBL's "ok" -----------------
// lines 239-244
function send(cmd){
  if(!port){log('> '+cmd,'tx');return}
  const lines=fw==='grbl'?toGrbl(cmd):[cmd];
  for(const l of lines){log('> '+l,'tx');txq.push(l)}
  pump();
}
// >> With no Arduino connected the command is only logged (simulation).
// >> If the board is running GRBL (fw==='grbl') the command is translated;
// >> if it runs pancake_manual_control.ino it is sent as "P1"/"P0" unchanged.

// line 248
async function pump(){if(waiting||!txq.length||!port)return; waiting=true; await rawWrite(txq.shift())}
// >> NOTE: this "pump()" is the send-queue pump, NOT the syrup pump. It sends the
// >> next queued line only when nothing is waiting for a reply.

// line 270 (inside onLine, which handles every line GRBL sends back)
  if(l==='ok'||l.startsWith('error')){waiting=false;pump()}
// >> GRBL's "ok" (or "error:N") releases the next line. So "M3 S1000" is only
// >> sent after GRBL has said ok to "G1 F1200".


// ---- 5. Writing the bytes to the USB serial port ----------------------------------
// line 222
async function rawWrite(t,nl=true){if(writer) try{await writer.write(new TextEncoder().encode(nl?t+'\n':t))}catch(e){}}
// >> Web Serial: the text plus a newline goes to the Uno at 115200 baud.


// ---- 6. Pump switched on automatically when GRBL starts -------------------------
// line 265 (inside onLine)
  if(l.startsWith('Grbl')){log(l);grblInit();return}
// lines 249-254
function grblInit(){
  fw='grbl'; txq=[]; waiting=false; needSync=true; st.queue=[]; st.move=null;
  $('connMsg').textContent='GRBL found: moves are sent as G1, pump as M3 S1000 (full). Position is where the nozzle sits now.';
  send('G21 G90'); if(st.pump) send('P1');
  clearInterval(poll); poll=setInterval(()=>rawWrite('?',false),200);
}
// >> Whenever GRBL prints its banner ("Grbl 1.1h ['$' for help]"), the page sends
// >> "G21 G90" (millimetres, absolute positions) and, if the switch is on, P1.
// >> GRBL prints the banner on connect AND after every reset, including the
// >> reset the Stop button causes (section 7).


// ---- 7. Stop button and the pump ---------------------------------------------------
// line 215
function stop(){st.stopReq=true;st.queue=[];sendNow('!');txq.length=0}
// lines 245-247
function sendNow(cmd){log('> '+cmd,'tx'); if(!port)return;
  if(fw==='grbl'&&cmd==='!'){rawWrite('!',false);setTimeout(()=>rawWrite('\x18',false),250);txq=[];waiting=false}  // feed hold, then reset: keeps position
  else rawWrite(cmd)}
// >> "!" pauses motion; 250 ms later Ctrl-X (\x18) resets GRBL, which turns the
// >> pump off. But st.pump is still true, so when GRBL's banner comes back,
// >> grblInit() sends P1 again and the pump restarts about a second later.
// >> To keep the pump off: flip the pump switch off before (or after) Stop.


// ---- 8. Pump state in the simulation (syrup trail) ----------------------------------
// line 168 (inside trailPoint)
  if(!st.pump||!st.move){seg=null;return}
// >> The on-screen syrup line is drawn only while st.pump is true and the
// >> simulated nozzle is moving.


// =============================================================================
// The same commands on the Arduino side, if pancake_manual_control.ino is flashed
// instead of GRBL (from pancake_manual_control.ino):
//
//   const uint8_t PUMP_PIN = 11;            // Z+ header -> L298N ENA
//   void setPump(bool on) {
//     pumpOn = on;
//     digitalWrite(PUMP_PIN, on ? HIGH : LOW);   // HIGH on ENA = 100% duty
//   }
//   ...in setup():   setPump(true);           // pump full on while the sketch runs
//   ...in handle():  case 'P': setPump(a != 0); report("Idle"); break;
//
// So "P1" sets D11 HIGH and "P0" sets it LOW; there is no G-code involved.
// =============================================================================

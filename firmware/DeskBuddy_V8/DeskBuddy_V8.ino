#include <ESP_I2S.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

constexpr int TOUCH_PIN = 27;
constexpr int SDA_PIN = 21;
constexpr int SCL_PIN = 22;
constexpr uint8_t OLED_ADDRESS = 0x3C;
constexpr unsigned long TAP_WINDOW = 600;
constexpr unsigned long LONG_TOUCH = 2000;
constexpr unsigned long DEBOUNCE = 25;
constexpr unsigned long SUMMARY_TIME = 5000;

Adafruit_SSD1306 display(128, 64, &Wire, -1);

enum Emotion { NEUTRAL, HAPPY, SAD, ANGRY, CONFUSED,
               CURIOUS, SLEEPY, SCARED };
Emotion emotion = NEUTRAL;
Emotion laptopEmotion = NEUTRAL;
unsigned long lastHostMessage = 0;
bool hostConnected = false;
constexpr unsigned long HOST_TIMEOUT = 15000;
const char* emotionNames[] = {"NEUTRAL", "HAPPY", "SAD", "ANGRY",
                             "CONFUSED", "CURIOUS", "SLEEPY", "SCARED"};

unsigned long lastFrame = 0;
float phase, bounce, shake, breathing, pupilX, pupilY;
bool blinking = false;

int tapCount = 0;
bool rawTouch = false, stableTouch = false, longTouchDetected = false;
unsigned long debounceTime = 0, touchStart = 0, lastRelease = 0;
unsigned long reactionStart = 0, reactionDuration = 0;

// Study stopwatch
bool studyRunning = false, showSummary = false;
unsigned long studyStart = 0, studyElapsed = 0, summaryStart = 0;

// Explicit declarations keep default arguments in one place.
void curve(int x, int y, int w, int h, bool upward, int thickness = 1);
void ellipse(int cx, int cy, int rx, int ry, bool filled = false);
void react(Emotion newEmotion, unsigned long duration);

void curve(int x, int y, int w, int h, bool upward, int thickness) {
  for (int i = 0; i <= w; i++) {
    float t = (float)i / w;
    float c = 4 * h * t * (1 - t);
    int py = upward ? y - c : y + c;
    display.fillCircle(x + i, py, thickness, SSD1306_WHITE);
  }
}
void ellipse(int cx, int cy, int rx, int ry, bool filled) {
  if (rx <= 0 || ry <= 0) return;
  if (filled) {
    for (int y = -ry; y <= ry; y++) {
      int w = rx * sqrtf(1.0f - (float)(y*y)/(ry*ry));
      display.drawFastHLine(cx-w, cy+y, 2*w+1, SSD1306_WHITE);
    }
  } else {
    for (float a = 0; a < 6.29; a += 0.04)
      display.drawPixel(cx+round(rx*cos(a)), cy+round(ry*sin(a)), SSD1306_WHITE);
  }
}
void drawNeutral() {
  if (blinking) {
    display.fillRoundRect(24,26,24,3,1,SSD1306_WHITE);
    display.fillRoundRect(80,26,24,3,1,SSD1306_WHITE);
  } else {
    display.fillRoundRect(24,12,24,29,10,SSD1306_WHITE);
    display.fillRoundRect(80,12,24,29,10,SSD1306_WHITE);
  }
  display.drawFastHLine(56,51,16,SSD1306_WHITE);
}
void drawHappy() {
  curve(17,34+bounce,38,19,true);
  curve(73,34+bounce,38,19,true);
  curve(48,44+bounce,32,11,false);
  display.drawLine(16,43,21,38,SSD1306_WHITE);
  display.drawLine(23,45,28,40,SSD1306_WHITE);
  display.drawLine(100,43,105,38,SSD1306_WHITE);
  display.drawLine(107,45,112,40,SSD1306_WHITE);
}
void drawSad() {
  curve(16,25,38,10,false);
  curve(74,25,38,10,false);
  display.drawLine(20,17,47,8,SSD1306_WHITE);
  display.drawLine(81,8,108,17,SSD1306_WHITE);
  curve(48,54,32,9+breathing,true);
  int tear = (millis()/65)%22;
  ellipse(24,36+tear,2,3,true);
  ellipse(104,36+tear,2,3,true);
}
void drawAngry() {
  int x = round(shake/2);
  ellipse(35+x,34,19,15);
  ellipse(93+x,34,19,15);
  display.drawLine(16+x,7+bounce,53+x,21,SSD1306_WHITE);
  display.drawLine(75+x,21,112+x,7+bounce,SSD1306_WHITE);
  display.fillRoundRect(33+x,26,6,12,2,SSD1306_WHITE);
  display.fillRoundRect(90+x,26,6,12,2,SSD1306_WHITE);
  display.drawLine(51,55,77,51,SSD1306_WHITE);
}
void drawConfused() {
  ellipse(35,33,20,15);
  ellipse(88,27,17,21);
  ellipse(35+pupilX,33+pupilY,4,4,true);
  ellipse(88+pupilX/2,27+pupilY,4,7,true);
  display.drawLine(17,12+bounce,42,15,SSD1306_WHITE);
  curve(49,54,22,5,true);
  display.setTextSize(2);
  display.setCursor(113,2);
  display.print("?");
}
void drawCurious() {
  if (blinking) {
    display.drawFastHLine(14,27,40,SSD1306_WHITE);
    display.drawFastHLine(71,27,40,SSD1306_WHITE);
  } else {
    ellipse(34,27,22,24);
    ellipse(91,27,22,24);
    ellipse(34+pupilX,27+pupilY,9,13,true);
    ellipse(91+pupilX,27+pupilY,9,13,true);
  }
  ellipse(64,55,5,5);
}
void drawSleepy() {
  curve(16,30+breathing,38,8,false);
  curve(74,30+breathing,38,8,false);
  ellipse(64,51,8+breathing,5+breathing);
  int z = (millis()/200)%12;
  display.setTextSize(2);
  display.setCursor(102,14-z);
  display.print("Z");
  display.setTextSize(1);
  display.setCursor(118,8-z/2);
  display.print("z");
}
void drawScared() {
  ellipse(34+shake,27,22,23);
  ellipse(94+shake,27,22,23);
  display.fillRoundRect(31+shake,19,6,16,2,SSD1306_WHITE);
  display.fillRoundRect(91+shake,19,6,16,2,SSD1306_WHITE);
  ellipse(64+shake,55,11,5+breathing);
}

// Convert milliseconds into hours:minutes:seconds.
void formatTime(unsigned long elapsed, char* out, size_t size) {
  unsigned long seconds = elapsed / 1000;
  snprintf(out, size, "%02lu:%02lu:%02lu",
           seconds / 3600, (seconds / 60) % 60, seconds % 60);
}

void drawStudyClock() {
  unsigned long elapsed = studyRunning ? millis() - studyStart : studyElapsed;
  char clockText[16];
  formatTime(elapsed, clockText, sizeof(clockText));

  // Mini animated eyes above the timer.
  if (showSummary) {
    curve(38,17,16,8,true);
    curve(74,17,16,8,true);
  } else if (blinking) {
    display.fillRoundRect(40,11,13,2,1,SSD1306_WHITE);
    display.fillRoundRect(75,11,13,2,1,SSD1306_WHITE);
  } else {
    display.fillRoundRect(40,4,13,15,5,SSD1306_WHITE);
    display.fillRoundRect(75,4,13,15,5,SSD1306_WHITE);
  }

  // Center the time using the built-in 6-pixel-wide font.
  int digits = 0;
  while (clockText[digits]) digits++;
  display.setTextSize(2);
  display.setCursor((128 - digits * 12) / 2, 25);
  display.print(clockText);

  display.setTextSize(1);
  if (studyRunning) {
    display.setCursor(34, 52);
    display.print("FOCUS MODE");
  } else {
    display.setCursor(22, 52);
    display.print("SESSION DONE");
  }
}

bool recording=false, armed=false, thinking=false, speaking=false;
int mouth=0;
unsigned long thoughtStart=0;

// Milliseconds since the last real interaction. Heartbeats do not count.
unsigned long lastActivity=0;
bool sleepyDim=false;
bool previewIdle=false;

void wakeBuddy() {
  lastActivity=millis();
  if (sleepyDim) {
    display.dim(false);
    sleepyDim=false;
  }
}

float easeEye(float t) {
  if (t<=0) return 0;
  if (t>=1) return 1;
  return t*t*(3-2*t);
}

void idleEyes(int dx, int dy, int left, int right) {
  for(int i=0;i<2;i++){
    int h=i ? right : left;
    int r=h<20 ? h/2 : 10;
    display.fillRoundRect(24+56*i+dx,26+dy-h/2,24,h,r,SSD1306_WHITE);
  }
}

bool drawIdle(unsigned long t) {
  unsigned long glance=previewIdle?2000:6000;
  unsigned long wink=previewIdle?5700:18000;
  unsigned long yawn=previewIdle?9000:45000;
  unsigned long sleepAt=previewIdle?13000:90000;

  if (t>=sleepAt) {
    // Move the entire sleeping face a few pixels as it breathes.
    float breath=sin((t-sleepAt)*0.0018f);
    int dy=round(2*breath);
    int dx=round(3*sin((t-sleepAt)*0.00037f));
    curve(17+dx,26+dy,34,7,false);
    curve(73+dx,26+dy,34,7,false);
    ellipse(63+dx,49+dy,5,3+dy);
    for(int i=0;i<2;i++) {
      int rise=((t-sleepAt)/75+15*i)%30;
      int x=103+rise/2, y=30-rise;
      int w=rise>16?7:4;
      display.drawFastHLine(x,y,w+1,SSD1306_WHITE);
      display.drawLine(x+w,y,x,y+w,SSD1306_WHITE);
      display.drawFastHLine(x,y+w,w+1,SSD1306_WHITE);
    }
    if (!sleepyDim && t-sleepAt>=3000) {
      display.dim(true);
      sleepyDim=true;
    }
    return true;
  }

  if (t>=yawn && t-yawn<3200) {
    float a=(t-yawn)/1000.0f;
    float open=easeEye(a/1.2f)*(1-easeEye((a-1.8f)/1.4f));
    int h=29-round(26*open);
    idleEyes(0,round(4*open),h,h);
    ellipse(64,51,8+round(2*open),1+round(9*open));
    return true;
  }

  if (t>=wink && t-wink<1600) {
    float a=(t-wink)/1000.0f;
    float w=easeEye(a/0.22f)*(1-easeEye((a-.82f)/.32f));
    idleEyes(0,-round(w*2),29,29-round(26*w));
    curve(49,50-round(4*w),30,round(10*w),false);
    if(w>.75f) {
      display.drawFastHLine(109,13,9,SSD1306_WHITE);
      display.drawLine(113,9,113,17,SSD1306_WHITE);
    }
    return true;
  }

  if (t>=glance && t<yawn) {
    float a=((t-glance)%18000)/1000.0f;
    if(a<3.2f) {
      float x=easeEye(a/.34f)-2*easeEye((a-1.1f)/.48f)+easeEye((a-2.7f)/.5f);
      int dx=round(10*x);
      int h=(a>1.26f && a<1.38f)?3:29;
      idleEyes(dx,-round(2*x),h,h);
      display.drawFastHLine(56+dx/2,51,16,SSD1306_WHITE);
      return true;
    }
  }
  if(t>=yawn+3200) {
    drawSleepy();
    return true;
  }
  return false;
}

void animate() {
  phase = millis() / 1000.0;
  bounce = sin(phase*5)*2;
  shake = sin(phase*25)*2;
  breathing = sin(phase*2)*2;
  pupilX = sin(phase*2)*7;
  pupilY = cos(phase*1.5)*5;
  blinking = (millis()%3150) >= 3000;

  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextWrap(false);

  // A tap reaction temporarily overrides the study display,
  // but the stopwatch keeps running in the background.
  if (!reactionDuration && !speaking && (recording || thinking)) {
    drawCurious();
    display.fillRect(42,52,44,12,SSD1306_BLACK);
    for (int i=-2; i<=2; ++i) {
      int h=recording ? 2+int(3*(1+sin(phase*13+i*1.6))) : 0;
      if (recording) display.fillRoundRect(62+7*i,58-h/2,4,h,1,SSD1306_WHITE);
      else display.fillCircle(64+8*i,57,((millis()/175)%5 == i+2)?3:1,SSD1306_WHITE);
    }
  } else if (!speaking && reactionDuration == 0 && (studyRunning || showSummary)) {
    drawStudyClock();
  } else if (!speaking && !reactionDuration && drawIdle(millis()-lastActivity)) {
    // The idle routine has drawn the frame.
  } else {
    switch (emotion) {
      case NEUTRAL: drawNeutral(); break;
      case HAPPY: drawHappy(); break;
      case SAD: drawSad(); break;
      case ANGRY: drawAngry(); break;
      case CONFUSED: drawConfused(); break;
      case CURIOUS: drawCurious(); break;
      case SLEEPY: drawSleepy(); break;
      case SCARED: drawScared(); break;
    }
  }
  if (speaking) {
    display.fillRect(43,42,42,22,SSD1306_BLACK);
    ellipse(64,53,10+mouth/2,1+mouth,true);
  }
  display.display();
}

void react(Emotion newEmotion, unsigned long duration) {
  emotion = newEmotion;
  reactionStart = millis();
  reactionDuration = duration;
  Serial.print("TOUCH:");
  Serial.println(emotionNames[emotion]);
}

void toggleStudyTimer() {
  unsigned long now = millis();
  // Long press takes priority over a previous touch reaction.
  emotion = laptopEmotion;
  reactionDuration = 0;

  if (!studyRunning) {
    studyStart = now;
    studyElapsed = 0;
    studyRunning = true;
    showSummary = false;
    Serial.println("STUDY:START");
  } else {
    studyElapsed = now - studyStart;
    studyRunning = false;
    showSummary = true;
    summaryStart = now;
    char clockText[16];
    formatTime(studyElapsed, clockText, sizeof(clockText));
    Serial.print("STUDY:STOP ");
    Serial.println(clockText);
  }
}

void finishTaps() {
  if (tapCount == 1) react(SCARED,3500);
  else if (tapCount == 2) react(HAPPY,3500);
  tapCount = 0;
}

void handleTouch() {
  unsigned long now = millis();
  bool reading = digitalRead(TOUCH_PIN);
  if (reading != rawTouch) {
    rawTouch = reading;
    debounceTime = now;
  }

  if (tapCount > 0 && !stableTouch && !rawTouch &&
      now - lastRelease >= TAP_WINDOW) {
    finishTaps();
  }

  if (rawTouch != stableTouch && now - debounceTime >= DEBOUNCE) {
    stableTouch = rawTouch;
    if (stableTouch) {
      touchStart = now;
      longTouchDetected = false;
      if (tapCount > 0 && debounceTime - lastRelease >= TAP_WINDOW)
        finishTaps();
    } else {
      if (!longTouchDetected) {
        tapCount++;
        lastRelease = now;
        Serial.print("Tap count: ");
        Serial.println(tapCount);
        if (tapCount >= 3) {
          react(ANGRY,5000);
          tapCount = 0;
        }
      }
    }
  }

  // Only one start/stop action per continuous two-second hold.
  if (stableTouch && rawTouch && !longTouchDetected &&
      now - touchStart >= LONG_TOUCH) {
    longTouchDetected = true;
    tapCount = 0;
    toggleStudyTimer();
  }
}

I2SClass buddyOut;
void updateReaction();
void playReply(long remaining) {
  static int16_t mono[2048], output[4096];
  if (recording || remaining<=0 || remaining>1920000 || remaining%2) {
    Serial.println("ERR:SIZE_OR_BUSY");
    return;
  }
  buddyOut.setPins(26,33,25,-1);
  if (!buddyOut.begin(I2S_MODE_STD,16000,I2S_DATA_BIT_WIDTH_16BIT,I2S_SLOT_MODE_STEREO)) {
    Serial.println("ERR:SPEAKER");
    return;
  }
  wakeBuddy();
  speaking=true;
  thinking=false;
  armed=false;
  bool ok=true;
  Serial.println("MORE");
  while (remaining>0) {
    size_t n=remaining>4096 ? 4096 : remaining;
    if (Serial.readBytes((char*)mono,n)!=n) {ok=false; break;}
    remaining-=n;
    // Allow one packet to queue during this packet's playback.
    if (remaining) Serial.println("MORE");
    // 16k peak with a separate RMS limit per 128 ms (or shorter) packet.
    int64_t energy=0;
    for(size_t j=0;j<n/2;++j) {
      int sample=constrain((int)mono[j],-16000,16000);
      mono[j]=sample;
      energy+=(int64_t)sample*sample;
    }
    float rms=sqrtf((float)energy/(n/2));
    float scale=rms>11000.0f ? 11000.0f/rms : 1.0f;
    int peak=0;
    for(size_t j=0;j<n/2;++j) {
      int value=(int)(mono[j]*scale);
      output[2*j]=output[2*j+1]=value;
      if(abs(value)>peak) peak=abs(value);
    }
    mouth=peak/2000;
    lastHostMessage=millis();
    handleTouch();
    updateReaction();
    animate();
    if(buddyOut.write((uint8_t*)output,2*n)!=2*n) {ok=false;break;}
  }
  memset(output,0,sizeof(output));
  buddyOut.write((uint8_t*)output,sizeof(output));
  delay(100);
  buddyOut.end();
  speaking=false;
  Serial.println(ok ? "DONE" : "ERR:TRANSFER");
}

// Receive one newline-delimited command at a time, without blocking.
void handleSerial() {
  static char command[40];
  static size_t used = 0;
  static bool overflow = false;

  // Bound work per loop so serial traffic cannot starve touch detection.
  for (int i = 0; i < 128 && Serial.available() > 0; ++i) {
    char ch = (char)Serial.read();
    if (ch == '\r') continue;
    if (ch == '\n') {
      if (!overflow && used > 0) {
        command[used] = '\0';
        if (!strcmp(command,"PING")) Serial.println("V8_READY");
        else if (!strcmp(command,"WAKE")) wakeBuddy();
        else if (!strcmp(command,"DEMO")) { wakeBuddy(); previewIdle=true; }
        else if (!strcmp(command,"NORMAL")) { wakeBuddy(); previewIdle=false; }
        else if (!strcmp(command,"WAIT")) { thinking=true; thoughtStart=millis(); armed=false; }
        else if (!strcmp(command,"IDLE")) { thinking=false; armed=false; wakeBuddy(); }
        else if (!strncmp(command,"VOICE:",6)) playReply(atol(command+6));
        const char* name = command;
        if (strncmp(name, "EMOTION:", 8) == 0) name += 8;
        for (int e = 0; e < 8; ++e) {
          if (strcmp(name, emotionNames[e]) == 0) {
            laptopEmotion = (Emotion)e;
            lastHostMessage = millis();
            hostConnected = true;
            Serial.print("ACK:");
            Serial.println(name);
            break;
          }
        }
      }
      used = 0;
      overflow = false;
    } else if (!overflow) {
      if (used < sizeof(command) - 1) command[used++] = ch;
      else overflow = true;
    }
  }
}

void updateReaction() {
  unsigned long now = millis();
  if (hostConnected && now - lastHostMessage >= HOST_TIMEOUT) {
    hostConnected = false;
    laptopEmotion = NEUTRAL;
    Serial.println("HOST:TIMEOUT");
  }
  if (reactionDuration > 0 && now - reactionStart >= reactionDuration) {
    reactionDuration = 0;
  }
  if (reactionDuration == 0) emotion = laptopEmotion;
  if (showSummary && now - summaryStart >= SUMMARY_TIME && reactionDuration == 0) {
    showSummary = false;
  }
}

I2SClass buddyMic;

unsigned long started=0;
void serviceMic(){
  if(thinking) {
    if (millis()-thoughtStart<180000) return;
    thinking=false;
  }
  bool on=digitalRead(32)==LOW;
  if(!on) armed=true;
  if(recording && (!on || millis()-started>=5000)){
    buddyMic.end();
    recording=false;
    thinking=true;
    thoughtStart=millis();
    Serial.println("STOP");
    return;
  }
  if(on && armed && !recording){
    armed=false;
    buddyMic.setPins(18,19,-1,23);
    if(!buddyMic.begin(I2S_MODE_STD,16000,I2S_DATA_BIT_WIDTH_32BIT,I2S_SLOT_MODE_STEREO)){
      Serial.println("MIC_ERROR");
      return;
    }
    started=millis();
    recording=true;
    Serial.println("START");
  }
  if(!recording) return;
  static int32_t samples[512];
  static int16_t pcm[256];
  size_t bytes=buddyMic.readBytes((char*)samples,sizeof(samples));
  if(bytes<8 || bytes>sizeof(samples)) return;
  int frames=bytes/8;
  for(int i=0;i<frames;i++) pcm[i]=samples[2*i]>>16;
  Serial.printf("PCM:%d\n",frames*2);
  Serial.write((uint8_t*)pcm,frames*2);
}

void setup() {
  Serial.setRxBufferSize(8192);
  Serial.begin(460800);
  Serial.setTimeout(2500);
  pinMode(32,INPUT_PULLUP);
  pinMode(TOUCH_PIN, INPUT_PULLDOWN);
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.beginTransmission(OLED_ADDRESS);
  if (Wire.endTransmission() != 0) {
    Serial.println("OLED not detected!");
    while (true) delay(1000);
  }
  if (!display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDRESS)) {
    Serial.println("OLED initialization failed!");
    while (true) delay(1000);
  }
  display.clearDisplay();
  display.display();
  Serial.println("Desk Buddy V8 online");
}

void loop() {
  handleSerial();
  serviceMic();
  handleTouch();
  updateReaction();
  unsigned long now = millis();
  if (rawTouch || stableTouch || tapCount || reactionDuration || recording ||
      thinking || speaking || studyRunning || showSummary) wakeBuddy();
  if (recording && !reactionDuration) emotion=CURIOUS;
  if (now - lastFrame >= (recording ? 125 : 40)) {
    lastFrame = now;
    animate();
  }
}

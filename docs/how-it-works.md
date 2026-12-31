# How it works

All of this was read out of the programs of one IHU 3.2, and the numbers were measured in one car. The addresses are for the `DiPO.exe`
with the checksum `4971FD1F`; those of `0F5D5C05` are in `BUILDS`. What is different on an IHU 3.0 is [further down](#an-ihu-30). The code is the reference: [core/carplay.c](../core/carplay.c), [core/video.c](../core/video.c).

## Who does what in the car

| | |
|---|---|
| `DiPO.exe`, with `DipoClient.dll` | talks to the iPhone, always loaded at `0x10000` |
| `DIPOQUEUEMEM` | shared memory with the H.264 stream, "the ring" |
| the car's player | takes the pictures from the ring, with a decoder that is set up for 748 × 480 |
| the menu | tells `DiPO.exe` with one call what is on the screen |

The core replaces none of them. It works on the memory of `DiPO.exe` with `ReadProcessMemory` and `WriteProcessMemory`.

## Before anything is written

`known()` reads the code from `0x1E000` to `0x38000` and makes a checksum of it (FNV-1a over 32-bit words). Three builds are known: `4971FD1F`,
`0F5D5C05`, whose places are all `0x10` lower (found by zengchao0215 for Lysview), and `D9E75D0D` of an IHU 3.0 (found by kaamo5 for Lysview). The code also has to use each of our places. If it is another one, nothing is
written, and `carplay_link` is `LINK_OTHER`. Then `alone()` takes the name `CarPlayCoreOwner`, so that only one app does all this.

## 1. The larger picture, and 60 a second

At `0xD038C` is a pointer to the client, and from there:

| From the client | What |
|---|---|
| `+0x3C`, then `+0x60` | the settings: width, height, both in millimetres, features, pictures a second |
| `+0x2C`, then `+0x18` | what each further iPhone is told: width, height, both in millimetres |
| `+0x2C`, then `+0x10` | what each further iPhone is told: pictures a second |

The first iPhone after a start of the head unit is told the settings, which are then noted down for all that follow. So both have to be
written, and before the iPhone connects. The core writes 748 × 856 pixels, 134 × 153 mm and 60 pictures a second. The settings also scale
touches, so they always have to fit the iPhone that is connected at the moment.

There is a set of `+0x2C` for each connection. `DipoClient.dll` keeps them all in a list and tells every iPhone what is in the first, while the client leads to the
newest. So on an IHU 3.2 `told_32()` takes the first from that list: `0xA24FC` in the library, where `+0x1C` is how many there are and `+0x20` leads to them. That
was read in the library's code (`0x572B4` adds one, `0x576B4` gives the first) and has not been tried in a car.

How many pictures really come is up to the iPhone.

## 2. Getting the picture

The iPhone sends video only while CarPlay is on the screen. The menu says so with a call through shared memory
(`UI_FUNCDB_QUEUE_FUNCTION_nn`, a lock and two events), and `say()` makes the same call. After its answer `DiPO.exe` waits for the first
event once more, **without a limit**. Whoever makes this call has to set that event again, or the car has no CarPlay any more until it restarts.

An iPhone that is still connecting (3 at `SESSION`, connected is 4) is not asked. Even after that, its first word is that the car has the screen. If
the core has asked before that, `DiPO.exe` takes back what the core has noted, and the menu switches to the car's own CarPlay page, which ends the
app. `DiPO.exe` writes 0, 1 or 2 at `INPUT + 0x40` with each such word, so the core puts a 3 there while the iPhone connects, and asks once that is
gone: not before one second, and after five in any case.

Before the call, `take()` notes the screen as the phone's already. Then `DiPO.exe` asks the iPhone, but does not ask the menu to switch to
the car's own CarPlay page, which would end the app.

When the menu says something else (camera, call, message), the screen is the car's. The core waits, and asks again afterwards.

Who has the screen is one state, `phase` in `core/carplay.c`: `IDLE` → `CONNECTING` → `WAITING` → `OURS` → `LENT` → `WAITING`. `LENT` is the camera, a call or a
dark screen. What leads from one to the next is what `DiPO.exe` has noted, which stays until the menu's next word. `DiPO.exe` gives no signal that
the core could wait for without taking it from the car, so the core looks every 4 ms whether the menu has made a call, and then reads what is noted; no step depends on how soon it sees it.

At the end of the camera or a call the menu sometimes says "CarPlay", though another app was there before. `DiPO.exe` then notes the screen as
the car's, asks the iPhone, and has the menu switch to the car's own CarPlay page as soon as the iPhone answers. This ended the app in 2 of 5
times in a car. It cannot be put right after that word without a race against the iPhone's answer. So it is done before: `DiPO.exe` passes over
a word that equals the one at `STATUS`, and the core notes "CarPlay" there while the camera still has the screen. The menu's "CarPlay" then
does nothing but set the mark at `INPUT + 0x38`. The core sees the mark, says "other", which gives the screen to the car, and asks as ever.
The same goes for a camera that comes on again before the phone has been asked: `WAITING` → `LENT`.

The camera can also come on at the very moment of our own call. So `take_notes()` looks at `STATUS`, the owner and the menu's last word in the queue once more, and writes its own
notes, while it holds the queue's lock and right in front of our word. If the menu was quicker, nothing is written, and its word is looked at first.

**On an IHU 3.0 the iPhone may take the screen without being asked**: as soon as the car lets it, or right after it has said no. If the car is noted as the owner at that moment, `DiPO.exe` has the menu switch to the
car's own CarPlay page, and the app ends. mazzarin saw both in a car: 0.3 s after the permission, and 40 ms after a no. But `DiPO.exe` passes over what the iPhone says of the screen while that is noted as lent.
So `phone_took_it()` in [core/car30.c](../core/car30.c) notes it as lent for half a second, and looks whether the iPhone has taken it (`0xC9134`). If it has, it is not asked any more. If the camera or a call comes in that time,
the note is right already.

## 3. The ring

A record is its length, its data, and zeros up to a multiple of 4. Each picture is two records: 8 bytes of time, then H.264 in which each
unit has its length in front.

The core reads along without taking anything out. But the decoder of the car's player fails with a picture larger than 748 × 480. So `guard()`,
a thread that is more urgent than the player, takes large pictures out before the player sees them. The player then goes on waiting for its
first picture. Pictures in the car's own size are left to it.

## 4. Decoding and drawing

* The decoder is the car's: Renesas OpenMAX IL, `libomxr_core.dll`, component `OMX.RENESAS.VIDEO.DECODER.H264`.
* **Redraw on arrival.** Each decoded picture calls `video_came`. The example passes a queued Qt signal on to the window's thread, one at a time.
  There is no timer in between.
* **Copying.** The decoder's memory is slow to read. `copy_large()` reads 64 bytes with each access. As this may differ between head units,
  the first 60 pictures are copied in both ways in turn, and the faster way is kept.
* **Skipping.** If a newer picture has come out of the decoder already, the older one is not copied at all.
* **Three textures in turn.** The graphics may still be reading the last picture when the next one is written over it. Whether turns are faster is
  tried out with the first 480 pictures, and the faster way is kept. The `[draw]` lines of the log say how long each step takes. In a car all of them took 12 to 13 ms a picture, so shared memory (below) took their place.
* **Colours** are converted by the graphics chip, from two textures (brightness, and colour in pairs).
* **Anti-aliasing** is off in the example, as it costs a lot of drawing. If no picture was drawn at the last start, it is on again.

The unit's libraries take `float` arguments in other registers than this compiler puts them. So no function that takes a `float` is called.

Measured in the car:

| | |
|---|---|
| 748 × 856, before the faster copy, and with anti-aliasing on | 30 to 53 pictures a second came, about 30 were drawn, the decoder's queue was nearly empty |
| copying 30 pictures at 748 × 480 | 218 ms in the usual way, 135 ms with 64 bytes at a time |
| a touch, from the finger to `DiPO.exe` | 15 ms (median) |

The log has these numbers for every run, in the lines with `[speed]`, `[delay]` and `[video]`.

## 5. Touches

`DiPO.exe` gets all touches itself and keeps the last 60. It passes on those of the finger that it is told, counted from the corner of the
picture's place. So the core

* writes where the picture is (`0xD03AC`, then `+0xC`, and in the touch thread `+0xF0`),
* reads the kept touches, to find the finger that belongs to the press your page was told of, and
* names it with `IPI_DiPO::NotifyTouchEvent` of `IPILib.dll`.

The head unit does not tell the page of every swipe. So a swipe that begins on the picture is passed on without that. A tap that the page did not hear of is never passed on: it may
have been for something of the car's on top of the picture.

The times of the touches are 16 bits long and begin anew every 65.5 seconds. `whole()` takes care of that.

In the tile nothing is passed on, see the open questions.

### Two fingers

**Not tried in a car yet**, on no unit. Off until an app calls `carplay_fingers(2)`, and then from the iPhone's next connection on.

`DiPO.exe` tells the iPhone of a touch screen for one finger, and passes on one. Its `DipoClient.dll` sends each report through a pointer. The core puts a
piece of code into `DiPO.exe`'s memory (`into.c`) and has that pointer lead there (`inside.c`):

* When the iPhone asks what the car has, the description of the touch screen in the answer (71 bytes) is replaced by one for two fingers (119).
* With each report the second finger is read from the touches that `DiPO.exe` keeps, on the thread that sends the report. So there is no polling, and
  nothing has to be waited for. A report has 12 bytes then.
* Two fingers that go the same way to the side, 110 dots within 1.2 seconds, are a slide: the iPhone is told that both are gone, and `carplay_slides`
  goes up. The example then asks for the home screen, or, where the unit has no function for that, does what the car's icon in CarPlay does.

What an iPhone was told stays true until it goes: one that connected before gets reports for one finger, as ever.

**Nothing is changed on an unknown unit.** `DiPO.exe` has to be one of the three that are known, and the places that are used in its `DipoClient.dll` are
compared by a checksum. There are two that are known, one of an IHU 3.2 and one of an IHU 3.0. With another, `pinch_state` is `PINCH_OTHER`.

In a car with an IHU 3.2 the first form of this (CarPlay Full 0.6.10) did nothing: it looked for the connection in a register that the library has set to 0 by then. The log now says
what was not as expected (`[pinch] it asked what the car has`).

What only a car can show: whether the head unit's screen reports both fingers all the time, whether the iPhone takes the description, and whether the slide leads
out. In Apple Maps, zooming with two fingers needs iOS 26.

### Shared memory

Handing a picture over to OpenGL (`glTexSubImage2D`) is a copy on Qt's drawing thread: 15 to 19 ms of each picture in a car, beside the map. So
`shared.c` takes four pieces of memory from the unit's `GraphicsLib.dll` and has the unit's EGL make images of them (`eglCreateImageKHR` with a native
pixmap: width, height, format, address; the format is 2 for four bytes a dot, though `GraphicsLib.dll` says 0). The decoder's pictures are copied there once, and the graphics read them from there. A dot of such a texture is four bytes of the picture side
by side, and a shader of its own takes them apart.

Nobody has described this for the unit, so it has to prove itself. Test pictures are drawn unseen and every dot is compared. Then it is timed beside the
other way, and stays only if it is faster (`data\share-good`, `share-bad`). If a start ends badly twice while it is new, it is not used again.
With the format that `GraphicsLib.dll` says, a car found every dot wrong and went on in the other way. With 2 (0.3.4)
every dot was right, and a picture took 2.9 ms of the drawing thread instead of 13.3.

**Without any copy.** Once shared memory is known to be good, the decoder is asked for three more output buffers than it needs, and the graphics get
textures of these buffers themselves. One decoded picture is held back and tried out unseen: 16 rows of it, as the graphics read them, against what the
processor reads. If they are the same, pictures are drawn straight from the decoder's memory. A buffer goes back to the decoder only when it
is neither the newest picture, nor the one on the screen, nor the one before that; and before the decoder closes, the graphics let go of all of them.
If anything of this fails, it stays with shared memory (`data\direct-good`, `direct-bad`, and two bad ends as above). In a car it was right at the
first try (0.3.5).

**Nothing kept back.** By itself the unit's decoder sorts pictures, and so gives each one out only when the next has come: in a car 17 ms and one more
picture's time after it came, and after a pause up to a second. The iPhone's pictures come in the order in which they are shown, so the decoder is told not to
sort (`OMX.RENESAS.INDEX.PARAM.VIDEO.REORDER`, 7F004000, read out of its `libomxr_mc_vdcmn.dll`). In a car (0.3.6) a picture was then decoded 11 to 15 ms after it came, not 35 to 57, and on the screen after 17 to 24.

## 6. The map on the driver display

Off until an app calls `dim_map()`. From [Lysview 2.0](https://github.com/Zephyre195/lysviewv2.0) by Zephyre195, whose author has run it in a car. With
the changes below it has run in an XC40 too.

* **Asking for it** (`into.c`, `inside.c`, `map.c`). An iPhone draws a map of its own for a car's instrument cluster if the car names a second screen when it
  connects. The car's `DipoClient.dll` does not, so a piece of code is put into `DiPO.exe`'s memory, and two pointers in the library's server, which
  it calls on the way, lead there. It adds the second screen, answers the iPhone's request for stream 111, reads that, has the library's own functions
  decrypt it, and puts it into a ring. Before this, the places of the library that are used are compared by a checksum (`into.c`).
* **Decoding** (`map_video.c`, `h264/`): on the processor, with FFmpeg's decoder, so that the video chip is CarPlay's alone. `dim_way(1)` has the chip do it.
* **Drawing** (`display.c`). The driver display's map is a layer of the unit's display chip. Its two addresses are led to memory of our own, and
  back at the end. The car goes on drawing its map, unseen.

**No picture may be left out.** The iPhone sends one whole picture by itself, the first. If it is gone, as when the app is opened while the iPhone is
connected, `ask_for_key()` in `map.c` asks for another with `forceKeyFrame`. The screen's `uuid` has to be in `params`: beside the type, as
Lysview 2.0 has it, the iPhone sends one of the middle screen, and CarPlay ended with that in a car
([reported here](https://github.com/Zephyre195/lysviewv2.0/issues/1)). It is asked three times at most, and never again if the middle screen's comes
or CarPlay ends. In a car the picture came 0.1 seconds after it was asked for.

**Only one route.** `carplay_route` says who guides one: the iPhone or the car's own navigation. The one that starts ends the other's: DiPO.exe
tells the iPhone (`notifyRouteGuideStatus`). So the driver display has to show the car's map, without a route in it. For that the car has a setting: **Settings**, **My Car**, **Displays**,
**Driver Display Information**, **Show Map**. Without it the map is there only while the car itself guides, and goes when the iPhone begins to.

**The middle screen comes first.** It is still asked for at 60 a second (Lysview goes down to 30), and the map's threads are less urgent than all of
its own. When ten of its pictures wait for the decoder for a tenth of a second, or two times five seconds in a row are bad (`dim_watch`), the map is not
drawn any more. If that does not help, it is not decoded either, until the iPhone's next connection.

The log says every five seconds how many pictures of the map came and were drawn, and what that took (`[map] a second: ...`).

With the `DiPO.exe` `0F5D5C05` there is no map: where it has the library's address is not known (`places.ui`).

## An IHU 3.0

The unit's own decoder does the full view there too, 748 × 856, without the processor decoding anything. **This code has not run on an IHU 3.0 in this form.** What follows was
found in one car with an IHU 3.0, with a custom test app, in December 2026, and this code was made from that app's. "Seen" is what that car's logs say; the rest is marked.

### What is different

| | IHU 3.2 | IHU 3.0 |
|---|---|---|
| Decoder | `libomxr_core.dll` (OpenMAX) | There is no such file: loading it fails with error 126. The way in is DirectShow: `DecoderFilterH264.dll` |
| Drawing | OpenGL, in the window | `DTDVideoRenderer.dll`, on the unit's video plane, which lies under the window. The window has to be see-through there |
| Processor | Cortex-A15 | Cortex-A9. It has no `sdiv` and `udiv`, so the program is built without them for both, and `ihu/toolchain.py` looks that none is in it |
| `DiPO.exe` | `4971FD1F`, `0F5D5C05` | `D9E75D0D`, with other addresses and offsets |
| "Something else is on the screen" | 6 | 4. It drops larger numbers |
| The screen is the phone's | owner 3 and 4 | owner 2 as well |
| What the iPhone is told | one place, for all | an entry in a list for each connection, but the first one counts: `told_first()` |
| Pictures asked for | 60 a second | 60 a second, or 30: see [below](#60-pictures-a-second) |
| The screen is lent to the camera or a call | owner 1 and 2 | owner 1 |
| After an iPhone has connected | asked once its first word has come | asked after a second |

A new iPhone is also told that the car has the screen and that it may never take it. Only when the car takes the screen back from the unit's own CarPlay does that change. So
before the first question the car is made to take it back once: `let_go()`. That, and the rows from "Something else" to "What the iPhone is told", with the addresses, was found by kaamo5 for
[Lysview](https://github.com/kaamo5/lysviewv2.0). The ring is the same.

The last row is what this core did for both before. The newer way writes to `INPUT + 0x40`. What is at that place on an IHU 3.0 has not been read out of the program yet, so it is not done there.

In the code, what is done differently is in files of its own, and `carplay.c` does not ask which unit it is on: [core/car30.c](../core/car30.c) has what differs in talking with
`DiPO.exe` (`car` in [core/car.h](../core/car.h)), [core/rejoin30.c](../core/rejoin30.c) has an iPhone connect once more, and [core/plane.c](../core/plane.c) with [core/graph30.c](../core/graph30.c) what differs in decoding and showing (`picture_way` in
[core/internal.h](../core/internal.h)). The main loop, `run()`, is compiled once for each of the two ways from the same source, and which one runs is chosen once, when
`DiPO.exe` has been recognised. So a 3.2 does no work for a 3.0 in it. Places and numbers are in `BUILDS`. The tile and the map on the driver display are not there: the
video plane is used in full view only, and the place of `ui` is not known.

What is on the display is one state, `display` in `graph30.c`: `OFF` → `RISING` → `UP` → `LEAVING` → `OFF`, and `COVERED` from any of them when something else takes the display. The display
tells nobody that its mode has changed, as far as we know, so that is read ten times a second. A mode that is neither ours nor the one from before counts as somebody else's for as long as it stays.
Only when CarPlay is asked for from the beginning does the mode that is there then count as the car's own.

### The order that worked

1. **End the car's own player.** `DiPO.exe` has it load the same two filters before the first picture of each stream (read out of the programs). So
   `NVideoPlayerSystem::Stop` of `NDeviceLib.dll` is called first, as `DiPO.exe` does it itself. The event `AVCDECResEvent`, which is there while a program has
   the decoder, was gone within 60 ms, eight times of eight. The stream goes on without that player, but nobody empties the ring any more, so `read_ring()` does.
2. **Give the decoder the stream's type**, H.264 of 748 × 856, but 960 wide. That a stream 748 wide stays black without this is sls13n's finding, in [OpenIHU](https://github.com/x119/OpenIHU).
   It then offers 960 × 856, `NV2X`, 1,232,640 bytes.
3. **Join it to the renderer** through a pin of our own, which tells the renderer 748 × 856. The renderer said 0.
4. **Put the video plane up** (`NVideoSurface::Show`, then the display's mode 12), and only then start the filters, each by itself: `Pause`, then `Run`.
5. Each picture that comes out is 4 bytes: the address of the picture, in rows of 2048. It goes on to the renderer as it is, so no decoded picture is ever copied.

An earlier build of the test app did neither 1 nor 2, and the renderer refused to be joined (`80040207` without a type, `80004005` with one). Both came in the same build, so **which of the
two it takes, or whether it takes both, is not known**.

### Measured

| Stream | Pictures in | Out of the decoder | Taken by the renderer |
|---|---|---|---|
| 748 × 856, 56 seconds, with touches | 1380 | 1380 | 1373 |
| 748 × 856, two minutes, with touches | 2490 | 2490 | 2488 |
| 748 × 856, five minutes, with touches, until the reversing camera came on | 6112 | 6112 | 6106 |
| 748 × 480, four streams of 7 to 10 seconds | 1211 | 1211 | 1135 |

The iPhone was asked for 30 pictures a second, and sent that many while something moved. The renderer refused none. Those it did not get were left out by the app, which draws only
some while it catches up with what came before the filters ran, 215 to 360 ms after the first picture. The first picture of the large stream was with the renderer 14 ms after it went into the decoder.

### Take care

**The reversing camera uses the same video surface.** An app that hides its picture when the camera has taken the display hides the camera's: seen in a car by the authors of
[Android Auto+](https://github.com/aaayd/SensusAndroidAutoPlus), with a black picture behind the camera's buttons. While the display is in a mode that is neither ours nor the one
before it, the surface is left alone, and hidden once the display is given back (`graph30_tidy()`). The filters are let go meanwhile, and made anew afterwards. With CarPlay the
camera came on over a picture once in the car: the picture was off the screen 15 ms after the app had noticed, and the filters were gone after 44 ms. The display was not in the camera's mode yet then.
**That it is already has only been tested on a PC.**

**After the camera the car's own CarPlay page came up and closed the app.** 14 seconds after the camera had come on the menu said "CarPlay", the phone was given the
screen for the unit's own page, and the app was closed. `LENT` is there against this, as on an IHU 3.2: `D9E75D0D` too passes over a word that it has noted already, and sets the mark at `input + 0x38`.
What is different: only owner 1 is the camera or a call, 2 is the phone. And the word "CarPlay" also takes the screen from the camera, if it comes right after the camera's word, so
who has the screen is then put back with it (`menu_was_first()`).

The menu says "CarPlay" at the end even if full view was left meanwhile with the key for the home screen. So `LENT` goes on then, without a picture, until the camera is off, and `carplay_lent` is 2 for three seconds after it as ever.

A test app that does the same has run in a car: the full view came back about 2 seconds after the camera, each time, and the app stayed open when the home key was pressed meanwhile.
**The code in this core has only been tested on a PC.**

**The menu's word that the camera is on can be lost.** `DiPO.exe` only notes down what it is told and comes to it some milliseconds later. If the app says something in between, that
is what counts in the end. So `take()` looks again right before it writes, puts the menu's word back if it was first (`menu_was_first()`), and stops asking if only a trace of it is left. When the app
gives the screen back in that same moment it can still be lost; then the display's mode is what keeps the picture away.

**The radio.** With `AudioPriority = 0` (media) in `app.conf` the radio goes silent as soon as the app is opened. With 1 (other), as in the example, it goes on, and
a phone call over CarPlay works all the same. Both were seen in a car with an IHU 3.0.

### 60 pictures a second

As the unit joins the two filters, the decoder's thread gives each picture to the renderer and waits until it is on the screen. Decoding took about 8 ms in a car and drawing about 13, and
the renderer waits for the screen's next refresh: so each picture took two refreshes, and 30 a second was the most. When more came, only 12 to 29 were shown.

So a thread of its own draws (`drawer()` in [core/graph30.c](../core/graph30.c)). Our pin only lays a picture down, and the decoder goes on; a newer picture takes the place of one that still waits.
The decoder's pictures are addresses in its own memory, which stay valid for as long as later pictures build on them. So this is only done if the stream says that three or more are kept (an iPhone says 4)
and that each one is needed. mazzarin worked this out for [Mjolnir](https://github.com/mazzarin/sensus-apps), and saw in one car with an IHU 3.0:

| Asked for | While something was scrolled |
|---|---|
| 60, with the thread | 51 to 59 came, about 30 were shown |
| 30, with the thread | 25 came, and all were shown |
| 60, a map that moves | 31 to 36 came, and all were shown |

The renderer takes some 5 ms to convert a picture, and a thread of its own some 15 to copy it into the display: together more than one refresh, so nearly each picture stays for two.

**Even steps.** With 60 coming and 30 shown, the newest picture is one or two or three further than the last one, and the movement jerks although as many are shown as ever. In mazzarin's car 38 to 75 of 100 steps
were more than 8 ms too short or too long; with each second picture 14 to 23. So the thread takes the second one after the last ([core/ways.c](../core/ways.c), `WAY_SECOND`): two pictures wait at most, and a single one
waits a moment for the next. With a map that moves, some 30 come in a second, and each one is shown. This needs one picture more in the decoder's memory, so only if the stream keeps four. If the pictures
pile up in front of the decoder, that run shows the newest one again.

**Straight into the display.** The renderer's two steps are the same call to the unit's scaler, with an order of 41 words. So [core/direct.c](../core/direct.c) lets the first step write into the display's hidden
buffer at once, and asks for the swap itself. In mazzarin's car that took 5 ms a picture, 50 to 55 a second were shown, and 92 to 94 of 100 stayed for one refresh. There is time for each picture then, so each one is
shown (`WAY_ORDER`). Nothing in the renderer is changed, and it goes on alone wherever something is not as expected:

* only with the renderer that mazzarin has read (its table of functions is compared), and only while it draws in the way that is known;
* the first picture is drawn in both ways and compared, before anything of it is seen;
* right before each swap the core looks whether the video plane is still its own, because of the camera.

It is tried only after the thread that draws has gone well once, so from the next start or connection on. If the pictures pile up, this goes first, then each second picture, and the thread last.
There is no switch for it. The `[direct]` lines in the log say what it does.

**It is tried first, and given up if it does not go well** ([core/plane.c](../core/plane.c)). `data\draw-try` is there until it has gone well for 20 seconds, once. If a start finds it, that run does without, and after the
second time all later ones do (`data\draw-old`). It is also given up if the filters fail in that time, if the pictures pile up in front of the decoder for 10 seconds, or if the decoder has to wait for each
picture. Then the iPhone is asked for 30 from its next connection on, and the decoder draws as before. The way straight into the display has the same marks with `direct-`; without it the iPhone is still asked for 60. **The code in this core has only been tested on a PC.**

An iPhone that was told 30 by an earlier version keeps that until it is connected again.

**What to look at in a log.** [core/trace.c](../core/trace.c) keeps the way of each picture in memory: come, into the decoder, out of it, begun to be drawn, on the screen; and `[ways]` says each half minute how far the movement was off. The roughest and the smoothest four
seconds in which something was scrolled go into the log as `[path]`, once nothing moves any more, 20 pairs at most. There are only times in it, no pictures and no places of touches. `python tests/path.py LOG` reads them, and
those of Mjolnir too: so the two apps can be compared in the same car.

### Connecting once more without unplugging

An iPhone that was connected before the app was opened has the size 748 × 480 and keeps it until it is unplugged once. `DipoClient.dll` has a function that ends a session and one that
begins the next; `DiPO.exe` has it use both when the cable goes and comes. With `carplay_rejoin(1)` the core has `DiPO.exe` call the two while the cable stays in
([core/rejoin30.c](../core/rejoin30.c)). It takes about 10 seconds.

**There has to be a pause between the two.** Without one the iPhone comes back and takes the screen each time that it is asked, but sends no picture until it is unplugged. In a car,
with a custom test app:

| Pause | |
|---|---|
| 0.04 and 2.5 seconds | no picture |
| 3, 3.5, 4 and 6 seconds | the full view came |

An iPhone that has gone silent stays so: a further try did not help, also not with 15 seconds, only the cable did. So it is done once, with 3.5 seconds.

* **It is only done if the code of the two functions is known**, by its checksum. Not during a call, with the reversing camera on, or if the app ended in the middle of it the last time.
* **An iPhone begins several sessions within some seconds then**, and `DiPO.exe` says each time that it may never take the screen. So `let_go()` looks again after half a second, and does
  its step up to six times. If the iPhone says no all the same, it is asked again. These two are always so on
  an IHU 3.0, also without `carplay_rejoin(1)`.
* **If the app is closed meanwhile**, `carplay_end()` waits until the next session has begun. Otherwise the car's own CarPlay would have none until the iPhone is unplugged.
* **An iPhone keeps the size when the app is closed.** `data\full-phone` says which one that was, so that the next start of the app does not send it away for nothing.

**The code in this core has only been tested on a PC.**

### Not known

* How this core does with the reversing camera, with a call, and over hours. A custom test app did well with all three.
* Why only about 30 pictures a second are shown while something is scrolled, see [above](#60-pictures-a-second).
* Whether another IHU 3.0 behaves the same. This was one car.
* In which mode the camera leaves the display if the app ends while the camera is on. Should it be the picture's mode, nothing puts the old one back until the head unit restarts.

The filters, how they are joined and the video plane were worked out by Salru13 for Android Auto+; the credits are in [NOTICE.txt](../NOTICE.txt).

## Another DiPO.exe

For another version, these have to be found again, and a row with its checksum added to `BUILDS`:

* the addresses in `places` of `carplay.c`, and the offsets behind them,
* the numbers of what the menu says (`SAID_...`, `places.other`) and of the screen's owner (`OWNER_...`, `places.phone`),
* the form of the ring (`magic`) and of the call's queue (`QUEUE_ROOM`).

**Do not just change the checksum.** With wrong addresses this writes into the memory of a running program of the car.

## Open questions

* **The size after an update.** When the app was updated in the running car, the iPhone stayed at 748 × 480, even after it was connected again
  and although 748 × 856 was in the memory. A restart of the head unit without the iPhone helps: open the app, then connect the iPhone.
* **Drawn pictures.** Why only about 30 a second were drawn, although more were decoded.
* **Touches in the tile.** Passing them on works: the picture's place is then the tile's, moved up by the rows that are not shown. But the head
  unit gets the same swipes and turns the pages of its home screen with them, so both move (tried in a car). A way to keep the swipes from the
  head unit is not known. Taps alone could be passed on, with a button for full view: `screen_hole` leaves a place for one.
* **Another size while connected.** `DipoClient.dll` shows no sign of a way to do it within one connection. Having the iPhone
  [connect once more](#connecting-once-more-without-unplugging) is a way on an IHU 3.0. For a 3.2 it has not been looked at.
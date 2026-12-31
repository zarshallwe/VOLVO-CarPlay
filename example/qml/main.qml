// CarPlay Example - the least that a page needs: CarPlay wherever the app is, how things stand while there is none, and a way to full view.
//
// The window covers all 768 x 1024 pixels, see-through. shell.cpp sets the properties below, and the core draws the picture over this page.
import QtQuick 2.0

Item {
    id: plane
    width: 768; height: 1024

    property int safeX: 0                         // the app's place on the screen
    property int safeY: 0
    property int safeWidth: 0
    property int safeHeight: 0
    property int freeY: 0                         // on the home screen the unit takes the touches above this
    property int layoutState: 0                   // 2: closed on the home screen, 3: open there, 4: full view
    property int car: 0                           // carplay_link in core/carplay_core.h
    property int sum: 0                           // carplay_sum, with car -2: the number of a CarPlay program that is not known
    property int size: 0                          // carplay_size
    property int live: 0                          // carplay_live
    property int pictureHeight: 0                 // of the iPhone's picture while it is on the screen
    property int under: 0                         // carplay_plane. 1: an IHU 3.0, where the picture lies under this page and only in full view
    signal fullScreenAsked()
    signal command(int what, int value)           // 1: carplay_resize, 2: carplay_show(value), 3: carplay_press, 4: dim_map(value), 5: dim_way(value)
    property bool shown: layoutState === 3 || layoutState === 4
    property bool showing: shown && live === 2 && (full || !under)
    property bool full: layoutState === 4

    onShownChanged: command(2, shown ? 1 : 0)
    onCarChanged: if (car === 2 && shown) command(2, 1)      // after an iPhone was unplugged

    Rectangle {
        id: box
        objectName: "box"
        visible: plane.safeWidth > 0
        x: plane.safeX; y: plane.safeY; width: plane.safeWidth; height: plane.safeHeight
        color: plane.showing && plane.under ? "transparent" : "#131315"
        Text {
            objectName: "says"
            visible: !plane.showing
            anchors.centerIn: parent; anchors.verticalCenterOffset: (plane.freeY - plane.safeY) / 2
            width: parent.width - 72; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
            color: "#ffffff"; font.pixelSize: 32
            text: plane.car === -3 ? "Another CarPlay app is running. Only one can." : plane.car === -2 ? "This car has another CarPlay program: " + (plane.sum >>> 0).toString(16).toUpperCase() + ". Nothing was changed."
                : plane.car === -1 ? "The car's CarPlay program is out of reach." : plane.car === 0 ? "Looking for the car's CarPlay program."
                : plane.live === 3 ? "The iPhone connects once more, for the full view. This takes about 10 seconds." : plane.live === -5 ? "The iPhone did not come back. Unplug it and connect it again."      // car is 1 then
                : plane.car === 1 ? "Connect the iPhone."
                : plane.live < 0 ? "CarPlay did not come (" + plane.live + "). " + (plane.full ? "Tap to try again." : "Tap for full view.") : plane.live === 1 ? "Opening CarPlay." : plane.full ? "Tap to open CarPlay." : "Tap for full view."
        }
        MouseArea {
            objectName: "touch"
            anchors.fill: parent
            onPressed: if (plane.showing && plane.full) plane.command(3, 1)
            onClicked: if (!plane.full) plane.fullScreenAsked(); else if (plane.car === 2 && plane.live < 1) { if (plane.size === 0) plane.command(1, 1); plane.command(2, 1) }
        }
    }
}

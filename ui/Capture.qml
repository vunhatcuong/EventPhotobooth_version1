import QtQuick
import "../theme/retro_theme/qml" as Retro

Item {
    id: shot
    readonly property var s: booth.state
    readonly property bool shooting: s.page === "Capture"

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: ink.scrim }
            GradientStop { position: .18; color: "transparent" }
            GradientStop { position: .74; color: "transparent" }
            GradientStop { position: 1; color: ink.scrim }
        }
    }
    Rectangle {
        x: lay.screen_padding
        y: lay.screen_padding
        width: label.implicitWidth + lay.screen_padding
        height: lay.button_height
        radius: height/2
        color: ink.glass
        border.width: lay.border_width/2
        border.color: ink.background
        Text {
            id: label
            anchors.centerIn: parent
            text: "Capture   " + Math.min(s.done+1,s.total) + " / " + s.total
            font.family: typeface.heading_font
            font.pixelSize: typeface.button_size
            color: ink.button_text
        }
    }
    Retro.Action {
        visible: shot.shooting && !s.busy
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: lay.screen_padding
        width: lay.button_height * 2.3
        round: true
        light: true
        text: "Home"
        onClicked: booth.action("home","")
    }
    Retro.Action {
        visible: shot.shooting && !s.busy && settings.capture.touch_enabled && !!s.live
        objectName: "shutter"
        anchors.centerIn: parent
        width: lay.shutter_size
        height: width
        round: true
        symbol: "camera"
        Accessible.name: "Capture"
        enabled: !!s.live
        onClicked: booth.action("capture","")
    }
    ListView {
        id: strip
        objectName: "photoStrip"
        visible: count > 0
        anchors.bottom: parent.bottom
        anchors.bottomMargin: lay.spacing
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(count * (lay.thumb_width + lay.spacing),parent.width - lay.screen_padding*2)
        height: lay.thumb_height + lay.spacing
        orientation: ListView.Horizontal
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: s.done
        onCountChanged: if (count) Qt.callLater(positionViewAtEnd)
        delegate: Item {
            required property int index
            width: lay.thumb_width + lay.spacing
            height: strip.height
            Rectangle {
                anchors.centerIn: parent
                width: lay.thumb_width
                height: lay.thumb_height
                radius: lay.border_width
                color: index === strip.count-1 ? ink.accent : ink.button_text
                Image {
                    anchors.fill: parent
                    anchors.margins: lay.border_width/2
                    id: thumbnail
                    source: s.thumbs[index] || ""
                    asynchronous: true
                    autoTransform: true
                    sourceSize.width: lay.thumb_width
                    fillMode: Image.PreserveAspectCrop
                    clip: true
                    onStatusChanged: if (status === Image.Ready && anim.enabled) reveal.restart()
                    ParallelAnimation {
                        id: reveal
                        NumberAnimation { target: thumbnail; property: "opacity"; from: 0; to: 1; duration: anim.thumbnail_ms }
                        NumberAnimation { target: thumbnail; property: "scale"; from: anim.enter_scale; to: 1; duration: anim.photo_reveal_ms }
                    }
                }
            }
        }
    }
    Rectangle {
        anchors.centerIn: parent
        visible: s.count > 0
        width: typeface.countdown_size * 1.6
        height: width
        radius: width/2
        color: ink.countdown_glass
        border.color: ink.button_text
        border.width: lay.border_width
        Rectangle {
            anchors.fill: parent
            anchors.margins: lay.spacing
            radius: width/2
            color: "transparent"
            border.color: ink.background
            border.width: lay.border_width
        }
        Text {
            id: num
            anchors.centerIn: parent
            font.family: typeface.heading_font
            font.bold: true
            font.pixelSize: typeface.countdown_size
            text: s.count
            color: ink.button_text
            style: Text.Outline
            styleColor: ink.text
            onTextChanged: if (anim.enabled && s.count>0) tick.restart()
            ParallelAnimation {
                id: tick
                NumberAnimation { target: num; property: "scale"; from: anim.countdown_scale; to: 1; duration: anim.countdown_ms }
                NumberAnimation { target: num; property: "opacity"; from: 1; to: .6; duration: anim.countdown_ms }
            }
        }
    }
    Rectangle {
        anchors.fill: parent
        opacity: 0
        color: ink.flash
        property int serial: s.flash
        onSerialChanged: if (serial && anim.enabled) burst.restart()
        NumberAnimation on opacity { id: burst; running: false; from: 1; to: 0; duration: anim.camera_flash_ms }
    }
}

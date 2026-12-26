import QtQuick
import "../theme/retro_theme/qml" as Retro

Item {
    Retro.Marquee { title: "CHOOSE A FRAME" }

    ListView {
        id: frames
        objectName: "frames"
        anchors.centerIn: parent
        width: parent.width - 2 * (lay.screen_padding + lay.arrow_size + lay.spacing)
        height: parent.height * lay.carousel_height
        orientation: ListView.Horizontal
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        snapMode: ListView.SnapOneItem
        preferredHighlightBegin: (width - cardWidth) / 2
        preferredHighlightEnd: preferredHighlightBegin + cardWidth
        highlightRangeMode: ListView.StrictlyEnforceRange
        highlightMoveDuration: anim.enabled ? anim.template_select_ms : 0
        highlightMoveVelocity: -1
        readonly property real cardWidth: width / lay.visible_cards
        model: booth.state.frames
        delegate: Item {
            id: card
            required property var modelData
            required property int index
            width: frames.cardWidth
            height: frames.height
            readonly property bool focusedCard: ListView.isCurrentItem
            scale: tap.pressed ? anim.press_scale : focusedCard ? 1 : lay.side_scale
            opacity: focusedCard ? 1 : .76
            Behavior on scale { NumberAnimation { duration: anim.enabled ? anim.template_select_ms : 0; easing.type: Easing.OutCubic } }
            Behavior on opacity { NumberAnimation { duration: anim.enabled ? anim.template_select_ms : 0 } }

            Rectangle {
                anchors.centerIn: parent
                width: parent.width - lay.spacing * 2
                height: parent.height - lay.spacing * 2
                radius: lay.border_radius
                color: ink.button_text
                border.width: lay.border_width * (card.focusedCard ? 2 : 1)
                border.color: card.focusedCard ? ink.primary : ink.border
                Rectangle {
                    anchors.fill: parent
                    z: -1
                    y: lay.spacing
                    transform: Translate { y: lay.spacing / 2 }
                    color: ink.text
                    radius: parent.radius
                }
                Image {
                    anchors.fill: parent
                    anchors.margins: lay.spacing
                    anchors.bottomMargin: lay.button_height
                    source: card.modelData.url
                    asynchronous: true
                    sourceSize.height: height
                    fillMode: Image.PreserveAspectFit
                }
                Text {
                    anchors.bottom: parent.bottom
                    height: lay.button_height
                    width: parent.width - lay.spacing * 2
                    anchors.horizontalCenter: parent.horizontalCenter
                    verticalAlignment: Text.AlignVCenter
                    horizontalAlignment: Text.AlignHCenter
                    elide: Text.ElideMiddle
                    text: card.modelData.name.replace(/\.png$/i,"").replace(/_/g," ")
                    font.family: typeface.heading_font
                    font.pixelSize: typeface.button_size
                    color: ink.text
                }
                MouseArea {
                    id: tap
                    anchors.fill: parent
                    enabled: !booth.state.busy
                    onClicked: booth.action("select",card.modelData.name)
                }
            }
        }
    }

    Repeater {
        model: 2
        Retro.Action {
            required property int index
            objectName: index ? "nextFrame" : "previousFrame"
            Accessible.name: index ? "Next frame" : "Previous frame"
            width: lay.arrow_size
            height: width
            round: true
            x: index ? parent.width - width - lay.screen_padding : lay.screen_padding
            anchors.verticalCenter: parent.verticalCenter
            enabled: !booth.state.busy && (index ? frames.currentIndex < frames.count-1 : frames.currentIndex > 0)
            onClicked: {
                frames.cancelFlick()
                frames.currentIndex += index ? 1 : -1
            }
            Item {
                width: parent.width * .28
                height: width
                anchors.centerIn: parent
                rotation: parent.index ? 45 : 225
                Rectangle { width: parent.width; height: lay.border_width*3; color: ink.button_text; radius: height/2 }
                Rectangle { anchors.right: parent.right; height: parent.height; width: lay.border_width*3; color: ink.button_text; radius: width/2 }
            }
        }
    }
    Retro.Action {
        x: lay.screen_padding
        anchors.bottom: parent.bottom
        anchors.bottomMargin: lay.screen_padding
        width: lay.button_height * 2.5
        text: "Home"
        light: true
        onClicked: booth.action("home","")
    }
    Retro.Action {
        anchors.bottom: parent.bottom
        anchors.bottomMargin: lay.screen_padding
        anchors.horizontalCenter: parent.horizontalCenter
        text: "Choose frame    " + (frames.currentIndex+1) + " / " + frames.count
        enabled: frames.currentIndex >= 0 && !booth.state.busy && !frames.moving
        onClicked: booth.action("select",frames.model[frames.currentIndex].name)
    }
}

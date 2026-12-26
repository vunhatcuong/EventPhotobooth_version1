import QtQuick
import QtQuick.Controls.Basic
Button {
    id: btn
    property bool light: false
    property bool prominent: false
    property string symbol: ""
    property bool round: false
    implicitWidth: lay.button_height * 5
    implicitHeight: lay.button_height
    focusPolicy: Qt.NoFocus
    scale: down ? anim.press_scale : 1
    Behavior on scale { NumberAnimation { duration: anim.enabled ? anim.button_press_ms : 0 } }
    opacity: enabled ? 1 : 0.55
    background: Rectangle {
        radius: btn.round ? height/2 : lay.border_radius
        color: btn.light ? ink.background : ink.primary
        border.width: lay.border_width
        border.color: btn.light ? ink.border : ink.text
        Rectangle {
            anchors.fill: parent; anchors.margins: lay.border_width*2
            radius: parent.radius; color: "transparent"
            border.color: btn.light ? ink.border : ink.accent
        }
        Rectangle {
            visible: fx.button_shadow
            z: -1; width: parent.width; height: parent.height; y: lay.border_width*2
            radius: parent.radius; color: ink.text
        }
    }
    contentItem: Text {
        leftPadding:btn.symbol?height*.56:0
        text: btn.text; color: btn.light ? ink.text : ink.button_text
        font.family: typeface.heading_font; font.pixelSize: typeface.button_size*(btn.prominent?1.55:1.2)
        font.bold: true
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        Canvas {
            visible: !!btn.symbol
            width:btn.text ? Math.min(parent.height*.5,parent.width*.22) : Math.min(parent.height,parent.width)*.52; height:width
            x:btn.text?(parent.width-parent.contentWidth+parent.leftPadding)/2-width*1.4:(parent.width-width)/2
            anchors.verticalCenter:parent.verticalCenter
            onPaint: {
                let p=getContext("2d")
                p.fillStyle=parent.color
                p.fillRect(0,height*.23,width,height*.68)
                p.fillRect(width*.29,height*.11,width*.42,height*.2)
                p.fillStyle=btn.light?ink.background:ink.primary
                p.beginPath();p.arc(width*.5,height*.56,width*.265,0,Math.PI*2);p.fill()
                p.fillStyle=parent.color
                p.beginPath();p.arc(width*.5,height*.56,width*.18,0,Math.PI*2);p.fill()
            }
        }
    }
}

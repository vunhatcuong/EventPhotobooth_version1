import QtQuick
import "../theme/retro_theme/qml" as Retro
Item {
    Item {
        width:parent.width*.54; height:parent.height*.62; x:parent.width*.03; y:parent.height*.05
        rotation:typeface.script_tilt
        Repeater {
            model: ["Retro","Photobooth"]
            Retro.Marquee.ScriptTitle {
                required property string modelData
                required property int index
                caption: modelData
                rotation: 0
                pixelSize: typeface.logo_size*2.17
                flourish: index===1
                sparkles: index===0
                width: parent.width
                height: pixelSize*1.45
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset: (index-.60)*pixelSize*.99
            }
        }
        Text {
            anchors.bottom:parent.bottom; anchors.horizontalCenter:parent.horizontalCenter
            text:"Capture Your Moments"; color:ink.text
            font.family:typeface.heading_font; font.pixelSize:typeface.heading_size; font.italic:true
        }
    }
    Image {
        source:"../theme/retro_theme/assets/images/camera.png"; asynchronous:true
        width:parent.width*.47; height:width*.55; x:parent.width*.515; y:parent.height*.32
        fillMode:Image.PreserveAspectFit; rotation:5
    }
    Retro.Action {
        anchors.horizontalCenter:parent.horizontalCenter; y:parent.height*.79
        width:lay.button_height*8; height:lay.button_height*1.45; round:true
        symbol:"camera"; prominent:true; text:"TOUCH TO START"; enabled:!booth.state.busy
        onClicked:booth.action("start","")
    }
}

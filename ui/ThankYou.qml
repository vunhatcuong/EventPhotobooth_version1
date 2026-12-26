import QtQuick
import "../theme/retro_theme/qml" as Retro

Item {
    Retro.Marquee.ScriptTitle {
        anchors.centerIn: parent
        width: parent.width*.94
        height: pixelSize*1.5
        caption: "Thank You!"
        pixelSize: typeface.thank_you_size
        flourish: true
        sparkles: true
    }
}

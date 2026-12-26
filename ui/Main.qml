import QtQuick
import QtQuick.Controls
import QtMultimedia
import "../theme/retro_theme/qml" as Retro
ApplicationWindow {
    id: win
    width: Screen.width * .8; height: width*lay.reference_height/lay.reference_width
    visibility: settings.ui.fullscreen ? Window.FullScreen : Window.Windowed
    color: ink.film
    title: "EventPhotobooth"
    font.family: typeface.body_font
    font.pixelSize: typeface.body_size
    readonly property var s: booth.state
    readonly property var pages: ["Welcome","TemplateSelection","Capture","Preview","ThankYou"]
    readonly property bool cameraPage: s.page === "Capture"
    Image {
        objectName: "liveBackdrop"
        anchors.fill: parent
        visible: win.cameraPage
        source: win.cameraPage ? win.s.live : ""
        cache: false
        fillMode: Image.PreserveAspectCrop
        clip: true
    }
    Text {
        visible: win.cameraPage && !win.s.live
        anchors.centerIn: parent
        text: "Connecting camera..."
        font.pixelSize: typeface.body_size
        color: ink.background
    }
    Item {
        width: lay.reference_width; height: lay.reference_height
        anchors.centerIn: parent
        scale: Math.min(win.width/width, win.height/height)
        Retro.Paper { anchors.fill: parent; visible: !win.cameraPage }
        Repeater {
            model: win.pages
            Loader {
                required property string modelData
                anchors.fill: parent
                property bool current: win.s.page === modelData
                active: current || opacity>0
                visible: active
                source: modelData+".qml"
                opacity: current ? 1 : 0
                enabled: current
                Behavior on opacity { NumberAnimation { duration: !anim.enabled ? 0 : modelData==="Preview"?anim.preview_ms:modelData==="ThankYou"?anim.thank_you_ms:anim.screen_transition_ms } }
                transform: Translate {
                    x: (1-parentOpacity)*lay.screen_padding
                    property real parentOpacity: current ? 1 : 0
                    Behavior on parentOpacity { NumberAnimation { duration: anim.enabled?anim.screen_transition_ms:0 } }
                }
            }
        }
        Column {
            visible: win.s.page==="Activation"
            anchors.centerIn: parent; spacing: lay.spacing
            Text { text:"EventPhotobooth   /   Activation"; font.family:typeface.heading_font; font.pixelSize:typeface.heading_size; color:ink.primary }
            TextField { width:lay.reference_width*.65; text:win.s.machine; readOnly:true; selectByMouse:true; font.pixelSize:typeface.body_size }
            Text { text:"Install license.key and check again."; color:ink.text; font.pixelSize:typeface.body_size }
            Retro.Action { text:"Check license"; onClicked:booth.action("activate","") }
        }
        Rectangle {
            anchors.horizontalCenter:parent.horizontalCenter; y:lay.spacing
            width:notice.width+lay.screen_padding; height:lay.button_height
            visible:win.s.error.length>0; color:ink.text;radius:lay.border_radius
            Text { id:notice; anchors.centerIn:parent; text:win.s.error; font.pixelSize:typeface.body_size; color:ink.button_text }
        }
    }
    Shortcut { sequence:settings.capture.keyboard_key; autoRepeat:false; enabled:settings.capture.remote_enabled && win.s.page==="Capture"; onActivated:booth.action("remote","") }
    Video {
        id: movie; objectName:"waitingMovie"; anchors.fill:parent
        source: win.s.video ? idleUrl : ""
        fillMode:VideoOutput.PreserveAspectCrop
        loops:settings.idle.loop?MediaPlayer.Infinite:1
        volume:settings.idle.volume
        opacity:win.s.video?1:0
        visible:opacity>0
        Behavior on opacity { NumberAnimation { duration: anim.enabled?anim.waiting_ms:0 } }
        autoPlay:true
        onErrorChanged: if(error!==MediaPlayer.NoError) booth.action("wake","")
        onPlaybackStateChanged: if(playbackState===MediaPlayer.StoppedState && win.s.video) booth.action("wake","")
        MouseArea { anchors.fill:parent; onClicked:booth.action("wake","") }
    }
}

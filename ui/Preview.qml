import QtQuick
import QtQuick.Controls.Basic
import "../theme/retro_theme/qml" as Retro

Item {
    id: preview
    property bool enlarged: false
    readonly property var stateData: booth.state
    readonly property bool locked: stateData.busy
    readonly property bool printError: stateData.error.indexOf("Print not confirmed") === 0

    readonly property real actionCenter: Math.max(width*lay.preview_action_center,
        printCard.x + (printCard.width + photo.paintedWidth)/2 + width*.29)
    readonly property real titleWidth: (width-actionCenter-lay.screen_padding)*2

    Canvas {
        anchors.fill: parent
        onPaint: {
            const p = getContext("2d")
            p.reset()
            const w = width, h = height
            const glow = p.createRadialGradient(w*.56,h*.48,0,w*.56,h*.48,w*.61)
            glow.addColorStop(0,ink.button_text)
            glow.addColorStop(1,ink.preview_cream)
            p.fillStyle=glow
            p.fillRect(0,0,w,h)
            p.save()
            p.translate(w*.52,h*.55)
            p.globalAlpha=.23
            p.fillStyle=ink.flash
            for(let i=0;i<20;i++){
                p.beginPath(); p.moveTo(0,0); p.lineTo(w,0); p.lineTo(w,w*.14); p.fill()
                p.rotate(Math.PI/10)
            }
            p.restore()
            p.save()
            p.beginPath()
            p.roundedRect(lay.spacing,lay.spacing,w-2*lay.spacing,h-2*lay.spacing,lay.screen_padding,lay.screen_padding)
            p.clip()
            const hues=[ink.preview_red,ink.script_gold,ink.preview_teal]
            for(let side=0;side<2;side++){
                for(let i=0;i<3;i++){
                    const a=w*(.30-i*.068), b=h*(.35-i*.078)
                    p.beginPath(); p.moveTo(0,0); p.lineTo(a,0)
                    p.quadraticCurveTo(a*.27,b*.17,0,b)
                    p.closePath(); p.fillStyle=hues[i]; p.fill()
                    p.strokeStyle=ink.button_text; p.lineWidth=lay.border_width*2; p.stroke()
                }
                p.translate(w,h); p.rotate(Math.PI)
            }
            p.restore()
            if(fx.vintage_border){
                p.beginPath()
                p.roundedRect(lay.spacing*.75,lay.spacing*.75,w-lay.spacing*1.5,h-lay.spacing*1.5,lay.screen_padding,lay.screen_padding)
                p.strokeStyle=ink.preview_teal; p.lineWidth=lay.border_width*1.5; p.stroke()
            }
        }
    }

    Item {
        x: preview.actionCenter-width/2
        width: preview.titleWidth
        height: parent.height*lay.preview_action_top
        Canvas {
            anchors.horizontalCenter: parent.horizontalCenter
            y: lay.spacing
            width: 460*lay.preview_decoration_scale
            height: 300*lay.preview_decoration_scale
            onPaint: {
                const p=getContext("2d")
                p.reset()
                p.scale(width/460,height/300)
                p.translate(100,116)
                p.rotate(-.055)
                p.lineCap="round"
                function box(x,y,w,h,r,fill,stroke,line) {
                    p.beginPath(); p.roundedRect(x,y,w,h,r,r)
                    p.fillStyle=fill; p.fill()
                    if(stroke){p.strokeStyle=stroke;p.lineWidth=line;p.stroke()}
                }
                function dot(x,y,r,col) {
                    p.fillStyle=col;p.beginPath();p.arc(x,y,r,0,Math.PI*2);p.fill()
                }
                for(let side of [-1,1]){
                    p.save();p.translate(130,side<0?38:-12);p.scale(side,1)
                    for(let i=0;i<3;i++){
                        p.rotate(-.32)
                        p.beginPath();p.moveTo(158,34);p.lineTo(198,34)
                        p.strokeStyle=ink.flash;p.lineWidth=23;p.stroke()
                        p.strokeStyle=ink.preview_red;p.lineWidth=11;p.stroke()
                    }
                    p.restore()
                }
                box(10,66,255,88,15,ink.text,ink.flash,12)
                box(0,42,250,102,12,ink.button_text,ink.text,9)
                box(16,105,218,27,5,ink.primary,ink.text,5)
                box(94,-75,84,46,9,ink.text,ink.text,6)
                box(109,-65,54,24,4,ink.accent)
                box(40,-36,184,121,18,ink.button_text,ink.text,9)
                for(let i=0;i<3;i++)box(114+i*12,68,12,31,1,[ink.primary,ink.script_gold,ink.preview_teal][i])
                dot(132,24,51,ink.text);dot(132,24,38,ink.border);dot(132,24,31,ink.film)
                dot(143,13,9,ink.button_text);dot(67,-7,12,ink.primary)
            }
        }
        Repeater {
            model: 4
            Canvas {
                required property int index
                width: lay.spacing*(index%2 ? 2.1 : 3.4)
                height: width
                x: index<2 ? index*lay.spacing*3 : parent.width-width-(index-2)*lay.spacing*3
                y: parent.height*(index<2 ? .25+index*.10 : .65+(index-2)*.10)
                onPaint: {
                    const p=getContext("2d")
                    p.reset()
                    const r=width/2-lay.border_width
                    p.translate(width/2,height/2)
                    p.beginPath();p.moveTo(0,-r)
                    for(let i=0;i<4;i++){
                        p.quadraticCurveTo(r*.13,-r*.13,r,0)
                        p.rotate(Math.PI/2)
                    }
                    p.closePath()
                    p.fillStyle=[ink.script_gold,ink.preview_teal,ink.script_gold,ink.preview_red][index]
                    p.fill();p.strokeStyle=ink.flash;p.lineWidth=lay.border_width;p.stroke()
                }
            }
        }
        FontMetrics {
            id: titleMetrics
            font.family: typeface.display_font
            font.pixelSize: typeface.preview_title
        }
        Retro.Marquee.ScriptTitle {
            width: parent.width
            height: pixelSize*1.7
            y: parent.height*.62-height/2
            caption: "Your Photo is Ready!"
            pixelSize: typeface.preview_title*Math.min(1,width*.92/titleMetrics.advanceWidth(caption))
            flourish: true
        }
    }

    Item {
        id: printCard
        x: parent.width*lay.preview_photo_center-width/2
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width*lay.preview_photo_width
        height: parent.height*lay.preview_photo_height
        rotation: lay.preview_angle
        NumberAnimation on scale { from: anim.enter_scale; to: 1; duration: anim.enabled ? anim.preview_ms : 0 }
        Repeater {
            model: 4
            Rectangle {
                anchors.centerIn: parent
                anchors.verticalCenterOffset: lay.spacing/2
                width: photo.paintedWidth + index*lay.border_width*2
                height: photo.paintedHeight + index*lay.border_width*2
                radius: index*lay.border_width
                visible: photo.status === Image.Ready
                color: ink.text
                opacity: .075
            }
        }
        Image {
            id: photo
            objectName: "finalPhoto"
            anchors.fill: parent
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            source: preview.stateData.final
            cache: false
        }
        MouseArea {
            anchors.fill: parent
            enabled: !preview.locked && photo.status===Image.Ready
            onClicked: preview.enlarged = true
        }
    }

    component Choice: Button {
        id: button
        required property bool printButton
        width: lay.preview_button_width
        height: lay.preview_button_height
        focusPolicy: Qt.NoFocus
        scale: down ? anim.press_scale : 1
        Behavior on scale { NumberAnimation { duration: anim.enabled ? anim.button_press_ms : 0 } }
        opacity: enabled ? 1 : .64
        background: Rectangle {
            gradient: Gradient {
                GradientStop { position: 0; color: button.printButton ? ink.preview_red : ink.flash }
                GradientStop { position: 1; color: button.printButton ? ink.preview_dark : ink.preview_cream }
            }
            radius: height/2
            border.color: button.printButton ? ink.preview_red : ink.preview_teal
            border.width: lay.border_width*1.6
            Rectangle {
                z:-1; anchors.fill:parent
                transform: Translate { y: lay.spacing*.7 }
                color: button.printButton ? ink.preview_dark : ink.preview_home; radius: parent.radius
                visible: fx.button_shadow
            }
            Rectangle {
                anchors.fill: parent; anchors.margins: lay.border_width*2
                color:"transparent"; radius:height/2; border.color:ink.button_text; border.width:lay.border_width*1.6
            }
        }
        contentItem: Item {
            readonly property color foreground: button.printButton ? ink.button_text : ink.preview_home
            Canvas {
                width: parent.height*.62; height: width
                anchors.verticalCenter: parent.verticalCenter
                x: parent.width*.20
                onPaint: {
                    let p=getContext("2d")
                    p.scale(width/100,height/100)
                    p.strokeStyle=parent.foreground;p.fillStyle=parent.foreground
                    p.lineWidth=8;p.lineJoin="round";p.lineCap="round"
                    if(button.printButton){
                        p.beginPath();p.moveTo(24,31);p.lineTo(24,9);p.lineTo(76,9);p.lineTo(76,31);p.stroke()
                        p.beginPath();p.roundedRect(5,31,90,47,7,7);p.stroke()
                        p.fillStyle=ink.primary;p.fillRect(23,63,54,29);p.strokeRect(23,63,54,29)
                        p.beginPath();p.moveTo(36,77);p.lineTo(64,77);p.stroke()
                        p.beginPath();p.moveTo(79,45);p.lineTo(80,45);p.stroke()
                    }else{
                        p.beginPath();p.moveTo(6,46);p.lineTo(50,9);p.lineTo(94,46);p.stroke()
                        p.beginPath();p.moveTo(17,46);p.lineTo(50,19);p.lineTo(83,46);p.lineTo(83,89)
                        p.lineTo(61,89);p.lineTo(61,64);p.lineTo(39,64);p.lineTo(39,89);p.lineTo(17,89);p.fill()
                    }
                }
            }
            Text {
                x: parent.width*.49
                anchors.verticalCenter: parent.verticalCenter
                font.family: typeface.heading_font
                font.pixelSize: typeface.preview_action
                font.bold: true
                color: parent.foreground
                text: button.text
            }
        }
    }

    Column {
        x: preview.actionCenter-width/2
        y: parent.height*lay.preview_action_top
        spacing: lay.spacing*2.5
        enabled: !preview.locked && !preview.enlarged
        Choice {
            objectName: "printButton"
            printButton: true
            text: preview.locked ? "Saving?" : "Print"
            enabled: photo.status===Image.Ready && !preview.printError
            onClicked: booth.action("print","")
        }
        Choice {
            printButton: false
            text: "Home"
            onClicked: booth.action("home","")
        }
    }

    Rectangle {
        anchors.fill:parent; visible:preview.enlarged
        color:ink.glass
        Image { anchors.fill:parent; anchors.margins:lay.spacing; source:preview.enlarged ? photo.source : ""; fillMode:Image.PreserveAspectFit; asynchronous:true }
        MouseArea { anchors.fill:parent; onClicked:preview.enlarged=false }
    }
}

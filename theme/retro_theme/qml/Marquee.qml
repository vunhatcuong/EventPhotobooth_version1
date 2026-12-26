import QtQuick
Item {
    id: banner
    property string title
    property bool red: false
    anchors.horizontalCenter:parent.horizontalCenter
    y:lay.spacing*1.5
    width:label.implicitWidth+lay.screen_padding*4
    height:lay.button_height*1.35
    Rectangle {
        anchors.fill:parent
        radius:lay.border_radius
        color:ink.text
        transform:Translate { y:lay.border_width*2 }
    }
    Rectangle {
        anchors.fill:parent; radius:lay.border_radius
        border.color:ink.text; border.width:lay.border_width
        color:banner.red?ink.primary:ink.button_text
        Rectangle {
            anchors.fill:parent; anchors.margins:lay.border_width*2
            radius:lay.border_radius; border.color:banner.red?ink.accent:ink.border
            border.width:lay.border_width/2; color:"transparent"
        }
        Text {
            id:label; anchors.centerIn:parent
            text:banner.title; color:banner.red?ink.button_text:ink.text
            font.pixelSize:typeface.heading_size; font.family:typeface.heading_font
            font.bold:true; font.letterSpacing:lay.border_width/2
        }
        Repeater {
            model:2
            Canvas {
                width:lay.spacing*2; height:width
                x:index?parent.width-lay.screen_padding-width/2:lay.screen_padding-width/2
                anchors.verticalCenter:parent.verticalCenter
                onPaint:{
                    let p=getContext('2d')
                    p.fillStyle=banner.red?ink.accent:ink.primary
                    p.beginPath()
                    for(let j=0;j<10;j++){
                        let angle=Math.PI*j/5-Math.PI/2
                        let r=width*(j%2 ? .21 : .5)
                        p.lineTo(width/2+Math.cos(angle)*r,height/2+Math.sin(angle)*r)
                    }
                    p.closePath();p.fill()
                }
            }
        }
    }

    component ScriptTitle: Canvas {
        antialiasing: true
        smooth: true
        required property string caption
        required property real pixelSize
        property bool flourish: false
        property bool sparkles: false
        rotation: typeface.script_tilt
        Accessible.role: Accessible.StaticText
        Accessible.name: caption
        onCaptionChanged: requestPaint()
        onPixelSizeChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.save()
            ctx.font = pixelSize + "px " + typeface.display_font
            ctx.textAlign = "center"
            ctx.textBaseline = "alphabetic"
            const span = ctx.measureText(caption).width
            const baseline = height * .5 + pixelSize * .30
            ctx.translate(width * .5, baseline)
            if (flourish) {
                ctx.fillStyle = ink.script_gold
                ctx.beginPath()
                ctx.moveTo(-span*.25,pixelSize*.19)
                ctx.bezierCurveTo(-span*.14,pixelSize*.06,span*.32,pixelSize*.055,span*.44,pixelSize*.12)
                ctx.bezierCurveTo(span*.51,pixelSize*.16,span*.47,pixelSize*.27,span*.41,pixelSize*.25)
                ctx.quadraticCurveTo(span*.13,pixelSize*.12,-span*.25,pixelSize*.19)
                ctx.fill()
            }
            if (sparkles) {
                function sparkle(x,y,size,color) {
                    ctx.save()
                    ctx.translate(x,y)
                    ctx.fillStyle=color
                    ctx.beginPath()
                    ctx.moveTo(0,-size)
                    for(let i=0;i<4;i++){
                        ctx.quadraticCurveTo(size*.12,-size*.12,size,0)
                        ctx.rotate(Math.PI*.5)
                    }
                    ctx.fill()
                    ctx.restore()
                }
                sparkle(-span*.58,-pixelSize*.43,pixelSize*.09,ink.secondary)
                sparkle(-span*.62,-pixelSize*.24,pixelSize*.135,ink.script_gold)
                sparkle(span*.56,-pixelSize*.04,pixelSize*.09,ink.text)
                sparkle(span*.60,-pixelSize*.17,pixelSize*.12,ink.script_gold)
            }
            ctx.transform(1,0,-typeface.script_slant,1,-pixelSize*.03,0)
            const gradient=ctx.createLinearGradient(-span*.46,0,span*.46,0)
            gradient.addColorStop(0,ink.script_blue)
            gradient.addColorStop(.4,ink.script_violet)
            gradient.addColorStop(1,ink.script_pink)
            ctx.strokeStyle=ink.background
            ctx.lineJoin="round"
            ctx.lineWidth=pixelSize*.025
            ctx.strokeText(caption,0,0)
            ctx.fillStyle=gradient
            ctx.fillText(caption,0,0)
            ctx.restore()
        }
    }
}

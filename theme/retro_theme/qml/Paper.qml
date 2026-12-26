import QtQuick
Rectangle {
    color: ink.background
    Canvas {
        anchors.fill: parent
        onPaint: {
            let p=getContext("2d"), w=width, h=height
            p.fillStyle=ink.secondary
            p.fillRect(0,0,w,h)
            p.fillStyle=ink.background
            p.beginPath(); p.ellipse(-w*.09,-h*.12,w*1.18,h*1.32); p.fill()
            const bands=[ink.accent,ink.orange,ink.primary,ink.secondary]
            for(let i=0;i<bands.length;i++){
                let y=h*(.67+i*.055)
                p.fillStyle=bands[i]; p.beginPath(); p.moveTo(0,y)
                p.bezierCurveTo(.31*w,y+h*.27,.8*w,y+h*.36,w,y-h*.18)
                p.lineTo(w,h);p.lineTo(0,h);p.closePath();p.fill()
                p.strokeStyle=ink.background;p.lineWidth=lay.border_width;p.stroke()
            }
            if(fx.paper_texture){
                for(let i=0;i<w*h/38;i++){
                    p.globalAlpha=Math.random()*.14
                    p.fillStyle=i%2?ink.border:ink.flash
                    p.fillRect(Math.random()*w,Math.random()*h,Math.random()*lay.border_width,Math.random()*lay.border_width)
                }
            }
        }
    }
    Rectangle {
        anchors.fill: parent; anchors.margins: lay.spacing/2
        color:"transparent"; radius: lay.border_radius*2
        border.color: ink.button_text; border.width: lay.border_width*3
        visible: fx.vintage_border
    }
}

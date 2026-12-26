// Uses the C-booth Staff Manager icon paths and the existing local API.
const paths = {
    "overview": "M3 10l9-7 9 7 M5 9v12h5v-7h4v7h5V9",
    "booths": "M8 7H5a3 3 0 0 0-3 3v4a3 3 0 0 0 3 3h3 M16 7h3a3 3 0 0 1 3 3v4a3 3 0 0 1-3 3h-3 M8 12h8",
    "sessions": "M3 7h5l2-3h4l2 3h5v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
    "photos": "M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M16 8h.01",
    "prints": "M7 8V3h10v5 M7 17H3V8h18v9h-4 M7 14h10v7H7z M17 11h.01",
    "templates": "M3 3h18v18H3z M3 11h18 M11 3v18",
    "settings": "M9 3h6l1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
    "list": "M8 5h13 M8 12h13 M8 19h13 M3 5h.01 M3 12h.01 M3 19h.01",
    "close": "M6 6l12 12 M6 18L18 6",
    "refresh": "M20 10a8 8 0 1 0-1 6 M20 4v6h-6"
}
const el = selector => document.querySelector(selector)
const all = selector => [...document.querySelectorAll(selector)]
function node(tag, text, className) {
    const item = document.createElement(tag)
    if (text != null) item.textContent = text
    if (className) item.className = className
    return item
}
function icon(name) {
    const ns = 'http://www.w3.org/2000/svg'
    const svg = document.createElementNS(ns,'svg')
    const path = document.createElementNS(ns,'path')
    for (const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',
        'stroke-width':'1.8','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',class:'staff-icon'}))
        svg.setAttribute(k,v)
    path.setAttribute('d',paths[name])
    svg.append(path)
    return svg
}
all('[data-icon]').forEach(x=>x.prepend(icon(x.dataset.icon)))
const groups = {
    event:['Sự kiện',{name:'Tên sự kiện'}],
    camera:['Camera',{type:'Loại camera'}],
    capture:['Chụp ảnh',{countdown_seconds:'Đếm ngược (giây)',remote_enabled:'Chụp bằng phím',keyboard_key:'Phím chụp'}],
    printing:['Máy in',{mode:'Chế độ in',printer_name:'Tên máy in Windows',paper_size:'Khổ giấy',copies:'Số bản in'}],
    session:['Phiên chụp',{timeout_seconds:'Tự về trang chủ sau (giây)',thank_you_seconds:'Thời gian cảm ơn (giây)'}],
    idle:['Video chờ',{enabled:'Phát video chờ',timeout_seconds:'Bắt đầu sau (giây)'}]
}
const choices = {type:['webcam','canon','fujifilm'],mode:['mock','windows'],paper_size:['A5','A4']}
const names = {true:'Bật',false:'Tắt',mock:'Giả lập',windows:'Máy in Windows',webcam:'Webcam',canon:'Canon',fujifilm:'Fujifilm'}
const states = {
    completed:['Đã kết thúc','success'],interrupted:['Gián đoạn','warning'],cancelled:['Đã hủy','neutral'],timeout:['Hết giờ','warning'],
    queued:['Chờ in','info'],submitting:['Đang gửi','info'],submitted:['Đã gửi lệnh','info'],confirmed:['Đã in','success'],
    failed:['Lỗi in','error'],unknown:['Chưa xác nhận','warning'],simulated:['Giả lập','info'],
    available:['Sẵn sàng','success'],'not found':['Không tìm thấy','error'],live:['Trực tiếp','success'],
    'idle/offline':['Đang nghỉ hoặc mất kết nối','neutral'],
    Welcome:['Chờ khách','success'],TemplateSelection:['Đang chọn khung','info'],Capture:['Đang chụp','info'],
    Preview:['Xem ảnh','info'],ThankYou:['Cảm ơn','success']
}
function badge(value){
    const [label,tone] = states[value] || [value,'neutral']
    return node('span',label,'badge '+tone)
}
let csrf='', data=null, page='overview', offset=0, dirty=false, working=false
const limit=12
function message(text,error=false){
    const box=el(el('#entry').hidden?'#notice':'#login-error')
    box.textContent=text
    box.classList.toggle('error',error)
}
function drawer(open){
    document.body.classList.toggle('drawer-open',open)
    el('#menu').setAttribute('aria-expanded',String(open))
    el('.drawer-shade').hidden=!open
}
function signedOut(){
    csrf=''
    data=null
    dirty=false
    el('dialog').close()
    drawer(false)
    el('#entry').hidden=false
    el('#panel').hidden=true
    for(const selector of ['#fields','#album','#results','pre','.kpis','#devices']) el(selector).replaceChildren()
}
async function api(url,body){
    const response=await fetch(url,{method:body?'POST':'GET',cache:'no-store',
        headers:{'Content-Type':'application/json','X-Admin':'local','X-CSRF':csrf},
        body:body?JSON.stringify(body):undefined})
    if(response.status===401 || response.status===403){
        signedOut()
        throw Error(url==='/login'?'Tài khoản hoặc mật khẩu chưa đúng.':'Vui lòng đăng nhập lại.')
    }
    if(response.status===409 && url==='/api/clear_event')
        throw Error('Chưa thể xóa. Hãy chờ phiên chụp và hàng đợi in kết thúc rồi làm mới dữ liệu.')
    if(!response.ok) throw Error(response.status===409?'Không thể thực hiện. Kiểm tra cấu hình, phiên chụp và hàng đợi in.':
        response.status===504?'Quá thời gian chờ. Hãy làm mới để kiểm tra trước khi thử lại.':'Không thể kết nối với Booth.')
    return response.json()
}
function run(fn){
    return async event=>{
        event.preventDefault()
        if(working)return
        working=true
        const target=event.submitter || event.currentTarget
        target.disabled=true
        message('')
        try{await fn()}catch(e){message(e instanceof TypeError?'Không kết nối được với Booth.':e.message,true)}
        finally{target.disabled=false;working=false}
    }
}
function action(text,fn){
    const button=node('button',text)
    button.type='button'
    button.onclick=run(fn)
    return button
}
function overview(){
    const {sessions,config}=data
    const jobs=sessions.flatMap(s=>s.print_jobs)
    const stats=[
        ['sessions','Phiên chụp',sessions.length],
        ['photos','Ảnh gốc',sessions.reduce((n,s)=>n+s.originals.length,0)],
        ['templates','Ảnh đã ghép',sessions.filter(s=>s.final_image).length],
        ['prints','Đang chờ in',jobs.filter(j=>['queued','submitting'].includes(j.status)).length]
    ]
    el('.kpis').replaceChildren(...stats.map(([symbol,label,value])=>{
        const card=node('article',null,'panel kpi'), mark=node('span',null,'kpi-icon'), copy=node('div',null,'kpi-copy')
        mark.append(icon(symbol))
        copy.append(node('h2',label),node('strong',value))
        card.append(mark,copy)
        return card
    }))
    const devices=[['Booth',config.event.name,data.page],['Camera',names[config.camera.type] || config.camera.type,data.camera],
        ['Máy in',config.printing.printer_name,data.printer]]
    el('#devices').replaceChildren(...devices.map(([label,name,status])=>{
        const card=node('div',null,'device')
        card.append(node('small',label),node('b',name),badge(status))
        return card
    }))
}
function imageFor(s,i){
    const img=new Image()
    img.loading='lazy'
    img.alt=(i===-1?'Ảnh ghép':'Ảnh '+(i+1))+' · #'+s.session_id
    img.src='/photo/'+encodeURIComponent(s.session_id)+'/'+i
    return img
}
function album(s){
    el('#album-title').textContent='Phiên #'+s.session_id
    const box=el('#album')
    box.replaceChildren()
    function group(title,indices){
        const grid=node('div',null,'gallery')
        for(const i of indices){
            const image=imageFor(s,i)
            const link=node('a')
            link.href=image.src
            link.target='_blank'
            link.rel='noopener'
            link.append(image,node('span',image.alt))
            grid.append(link)
        }
        box.append(node('h3',title),grid)
    }
    if(s.final_image)group('Ảnh đã ghép',[-1])
    if(s.originals.length)group('Ảnh gốc',s.originals.map((_,i)=>i))
    el('dialog').showModal()
}
function printAction(s,job){
    const label=job?'Thử lại':'In lại'
    const event=data.config.event.name
    return action(label,async()=>{
        if(!confirm(label+' ảnh của phiên #'+s.session_id+'?'))return
        await api('/api/'+(job?'retry':'reprint'),{sid:s.session_id,job:job?.id,event})
        await refresh()
        message('Đã thêm yêu cầu vào hàng đợi in.')
    })
}
function table(headers,rows){
    const wrapper=node('div',null,'table-scroll')
    const grid=node('table'), head=grid.createTHead().insertRow(), body=grid.createTBody()
    for(const title of headers)head.append(node('th',title))
    for(const columns of rows){
        const row=body.insertRow()
        for(const value of columns)row.insertCell().append(value)
    }
    wrapper.append(grid)
    return wrapper
}
const stamp=date=>new Date(date).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'short'})
function records(){
    const recent=page==='overview'
    const query=recent?'':el('#search').value.trim().toLowerCase()
    let items=data.sessions.filter(s=>(s.session_id+' '+s.template).toLowerCase().includes(query))
    if(recent)items=items.slice(0,10)
    if(page==='photos')items=items.filter(s=>s.final_image||s.originals.length)
    if(page==='prints')items=items.flatMap(s=>s.print_jobs.map(job=>({s,job}))).sort((a,b)=>Date.parse(b.job.created_at)-Date.parse(a.job.created_at))
    offset=Math.min(offset,Math.max(0,Math.ceil(items.length/limit)-1))
    const slice=items.slice(offset*limit,(offset+1)*limit)
    el('.pager').hidden=items.length<=limit
    el('.pager span').textContent=(offset+1)+' / '+Math.ceil(items.length/limit)
    el('#prev').disabled=!offset
    el('#next').disabled=(offset+1)*limit>=items.length
    el('#records-title span').textContent=recent?'Phiên gần đây':el('#content h1').textContent+' ('+items.length+')'
    el('#all').hidden=!recent
    el('#search').hidden=recent
    const results=el('#results')
    if(!items.length){
        results.replaceChildren(node('div',query?'Không tìm thấy phiên phù hợp.':page==='prints'?'Chưa có lệnh in.':page==='photos'?'Chưa có ảnh.':'Chưa có phiên chụp trong sự kiện này.','empty'))
        return
    }
    if(page==='photos'){
        const gallery=node('div',null,'gallery')
        for(const s of slice){
            const button=action('',()=>album(s))
            button.append(imageFor(s,s.final_image?-1:0),node('span','Phiên #'+s.session_id),node('small',stamp(s.created_at)))
            gallery.append(button)
        }
        results.replaceChildren(gallery)
    }else if(page==='prints'){
        results.replaceChildren(table(['Phiên','Thời gian','Loại lệnh','Số bản','Trạng thái','Thao tác'],slice.map(({s,job})=>{
            const controls=node('div',null,'actions')
            if(s.final_image)controls.append(action('Xem ảnh',()=>album(s)))
            if(job.status==='failed'&&!job.retried)controls.append(printAction(s,job))
            return ['#'+s.session_id,stamp(job.created_at),({print:'In',retry:'Thử lại',reprint:'In lại'})[job.mode]||job.mode,
                String(job.settings?.copies??'—'),badge(job.status),controls]
        })))
    }else{
        results.replaceChildren(table(['Mã phiên','Thời gian','Khung ảnh','Ảnh gốc','Trạng thái','Thao tác'],slice.map(s=>{
            const controls=node('div',null,'actions')
            if(s.originals.length||s.final_image)controls.append(action('Xem ảnh',()=>album(s)))
            if(s.final_image)controls.append(printAction(s))
            return ['#'+s.session_id,stamp(s.created_at),s.template||'—',String(s.originals.length),badge(s.status),controls]
        })))
    }
}

function eventSuggestions(grid,field){
    const list=node('div',null,'event-suggestions')
    list.id='event-suggestions'
    list.hidden=true
    grid.append(list)
    field.autocomplete='off'
    field.maxLength=100
    field.placeholder='Chọn sự kiện đã có hoặc nhập tên mới'
    field.setAttribute('aria-controls',list.id)
    const normalize=text=>text.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('đ','d')
    function show(query){
        const search=normalize(query.trim())
        list.replaceChildren()
        for(const name of data.events || []){
            if(!normalize(name).includes(search))continue
            const button=node('button',name)
            button.type='button'
            button.onclick=()=>{
                field.value=name
                dirty=true
                field.focus()
                list.hidden=true
            }
            list.append(button)
        }
        list.hidden=!list.childElementCount
    }
    field.onfocus=()=>show('')
    field.onclick=()=>{if(list.hidden)show('')}
    field.oninput=()=>show(field.value)
    grid.onfocusout=e=>{if(!grid.contains(e.relatedTarget))list.hidden=true}
    grid.onkeydown=e=>{
        if(e.isComposing)return
        if(e.key==='Escape'){
            field.focus()
            list.hidden=true
        }else if(e.key==='ArrowDown' || e.key==='ArrowUp'){
            e.preventDefault()
            if(list.hidden)show('')
            const down=e.key==='ArrowDown'
            const target=e.target===field ? (down?list.firstElementChild:list.lastElementChild)
                : (down?e.target.nextElementSibling:e.target.previousElementSibling)
            ;(target || field).focus()
        }
    }
}
function fields(){
    const openGroups=new Set(all('#fields details[open]').map(d=>d.id))
    el('#fields').replaceChildren()
    for(const [key,[title,labels]] of Object.entries(groups)){
        const details=node('details')
        details.id='group-'+key
        details.open=openGroups.size?openGroups.has(details.id):key==='event'
        const grid=node('div',null,'settings-fields')
        const controls={}
        for(const [name,caption] of Object.entries(labels)){
            const value=data.config[key][name]
            const label=node('label',caption)
            const options=typeof value==='boolean'?[true,false]:choices[name]
            const field=node(options?'select':'input')
            if(options){
                for(const v of options)field.add(new Option(names[v]||String(v),String(v)))
            }else{
                field.type=typeof value==='number'?'number':'text'
                if(field.type==='number')field.step='any'
                field.required=true
                field.oninvalid=()=>{details.open=true}
            }
            field.name=key+'.'+name
            field.value=String(value)
            controls[name]=field
            label.append(field)
            grid.append(label)
            if(key==='event' && name==='name')eventSuggestions(grid,field)
        }
        function showWhen(toggle, value, ...dependents){
            function sync(){
                for(const input of dependents){
                    input.disabled=toggle.value!==value
                    input.parentElement.hidden=input.disabled
                }
            }
            toggle.onchange=sync
            sync()
        }
        if(key==='capture')showWhen(controls.remote_enabled,'true',controls.keyboard_key)
        if(key==='printing')showWhen(controls.mode,'windows',controls.printer_name,controls.paper_size)
        if(key==='idle')showWhen(controls.enabled,'true',controls.timeout_seconds)
        details.append(node('summary',title),grid)
        el('#fields').append(details)
    }
    const section=node('details')
    section.id='group-clear'
    section.open=openGroups.has(section.id)
    const grid=node('div',null,'settings-fields')
    const event=data.config.event.name
    const count=data.sessions.length
    const sessions=Object.fromEntries(data.sessions.map(s=>[s.session_id,s.created_at]))
    const clear=action('Xóa dữ liệu sự kiện',async()=>{
        if(dirty)throw Error('Hãy lưu hoặc bỏ thay đổi cấu hình trước khi xóa.')
        const confirmation=prompt('Xóa vĩnh viễn '+count+' phiên, ảnh gốc, ảnh ghép và lịch sử in của “'+event+'”?\nNhập đúng tên sự kiện để xác nhận.')
        if(confirmation===null)return
        if(confirmation!==event)throw Error('Tên sự kiện không khớp. Chưa xóa dữ liệu.')
        const result=await api('/api/clear_event',{event,confirmation,sessions})
        offset=0
        await refresh()
        if(result.remaining)throw Error('Đã xóa '+result.removed+' phiên. Còn '+result.remaining+' phiên chưa xóa hết. Hãy đóng các tệp đang mở và thử lại.')
        message('Đã xóa '+result.removed+' phiên của sự kiện '+event+'.')
    })
    clear.disabled=!count
    clear.className='clear-event'
    grid.append(node('div','Sự kiện “'+event+'” có '+count+' phiên trong lịch sử. Xóa cả ảnh gốc, ảnh ghép và lịch sử in. Thao tác này không thể hoàn tác.'),clear)
    section.append(node('summary','Xóa dữ liệu'),grid)
    el('#fields').append(section)
    dirty=false
}
function showPage(){
    if(!data)return
    const links=all('nav a')
    const current=links.find(link=>link.hash===location.hash)||links[0]
    for(const link of links){
        if(link===current)link.setAttribute('aria-current','page')
        else link.removeAttribute('aria-current')
    }
    const next=current.hash.slice(1)
    if(page!==next){
        offset=0
        el('#search').value=''
        message('')
        el('dialog').close()
        window.scrollTo(0,0)
    }
    page=next
    el('#content h1').textContent=current.textContent
    document.title=current.textContent+' · EventPhotobooth'
    for(const id of ['overview','settings','logs'])el('#'+id).hidden=page!==id
    el('#records').hidden=['settings','logs'].includes(page)
    if(page==='overview')overview()
    if(!el('#records').hidden)records()
    if(page==='logs')el('pre').textContent=data.logs||'Chưa có nhật ký.'
    drawer(false)
}
async function refresh(){
    const result=await api('/api')
    if(data && dirty && JSON.stringify(data.config)!==JSON.stringify(result.config)){
        if(!confirm('Cấu hình đã thay đổi. Bỏ phần đang sửa để nạp cấu hình mới?'))return
        dirty=false
    }
    data=result
    el('#event').textContent=data.config.event.name
    el('#updated').textContent='Cập nhật lúc '+new Date().toLocaleTimeString('vi-VN')
    el('#entry').hidden=true
    el('#panel').hidden=false
    if(!dirty)fields()
    showPage()
}
el('#toggle').onclick=()=>{
    const input=el('#password'), show=input.type==='password'
    input.type=show?'text':'password'
    el('#toggle').setAttribute('aria-pressed',String(show))
    el('#toggle').textContent=show?'Ẩn':'Hiện'
}
for(const event of ['keydown','keyup','blur'])el('#password').addEventListener(event,e=>{
    el('#caps').hidden=!e.getModifierState?.('CapsLock')
})
el('#login').onsubmit=run(async()=>{
    csrf=(await api('/login',{username:el('[name=username]').value,password:el('#password').value})).csrf
    el('#password').value=''
    await refresh()
})
el('#reload').onclick=run(refresh)
el('#config-form').oninput=()=>{dirty=true}
el('#config-form').onsubmit=run(async()=>{
    const updated=structuredClone(data.config)
    for(const [key,value] of new FormData(el('#config-form'))){
        const [group,name]=key.split('.')
        const type=typeof updated[group][name]
        updated[group][name]=type==='boolean'?value==='true':type==='number'?Number(value):value.trim()
    }
    await api('/api/config',updated)
    dirty=false
    await refresh()
    message('Đã lưu cấu hình.')
})
el('#reset').onclick=fields
el('#menu').onclick=()=>drawer(true)
el('.drawer-shade').onclick=()=>drawer(false)
el('nav').onclick=()=>drawer(false)
el('#close').onclick=()=>el('dialog').close()
el('dialog').onclose=()=>el('#album').replaceChildren()
el('#search').oninput=()=>{offset=0;records()}
el('#prev').onclick=()=>{offset--;records()}
el('#next').onclick=()=>{offset++;records()}
window.addEventListener('hashchange',showPage)
window.addEventListener('keydown',e=>{if(e.key==='Escape')drawer(false)})

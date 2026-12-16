'use strict'
const $ = id => document.getElementById(id)
const audio = $('audio'), seek = $('seek')
const time = ms => '00:' + String(Math.floor(ms/1000)).padStart(2,'0')
let active = -1, frame, pendingTime = 0
// Load the small preview once. The uncompressed track is also available offline.
async function loadTrack(){
  if(location.protocol==='file:'){
    audio.src='platform.wav'
    return
  }
  try{
    const track=audio.canPlayType('audio/mp4; codecs="mp4a.40.2"')?'preview.m4a':'platform.wav'
    const response=await fetch(track,{signal:AbortSignal.timeout(15000)})
    if(!response.ok) throw new Error('audio')
    const blob=await response.blob()
    if(blob.size<44) throw new Error('empty audio')
    const url=URL.createObjectURL(blob)
    audio.onerror=()=>{
      audio.onerror=null
      URL.revokeObjectURL(url)
      audio.src='platform.wav'
    }
    audio.src=url
  }catch{
    audio.src='platform.wav'
  }
}
const bars = score.levels.map(height => {
  const bar = document.createElement('i')
  bar.style.height = Math.max(6,height) + '%'
  $('levels').append(bar)
  return bar
})
const buttons = score.shots.map((shot,i) => {
  const b = document.createElement('button')
  b.innerHTML = '<small>0'+(i+1)+'</small>'+shot.name
  b.title = '跳到 '+time(shot.start)
  b.onclick = () => jump(shot.start)
  document.querySelector('.shots').append(b)
  return b
})
function update(){
  const t = audio.readyState ? Math.min(score.duration, Math.round(audio.currentTime*1000)) : pendingTime
  const i = Math.max(0,score.shots.filter(s=>s.start<=t).length-1)
  const shot = score.shots[i]
  if(active!==i){
    active = i
    buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)))
    $('scene').textContent = time(shot.start)+' – '+time(shot.end)
    $('lines').replaceChildren()
    for(const action of shot.actions){
      const row = document.createElement('div'), stamp = document.createElement('time')
      const [label,body] = action.split('　')
      stamp.textContent = label
      row.append(stamp,document.createTextNode(body))
      $('lines').append(row)
    }
  }
  let marked = false
  for(const row of $('lines').children){
    const end = Number(row.firstChild.textContent.split('–').pop().split(' ')[0])*1000
    const current = !marked && t<=end
    row.classList.toggle('current',current)
    marked ||= current
  }
  bars.forEach((bar,j)=>bar.classList.toggle('played',j/bars.length<=t/score.duration))
  seek.value = t
  seek.setAttribute('aria-valuetext',time(t))
  $('clock').firstChild.nodeValue = time(t)+' '
}
function jump(ms){
  pendingTime=ms
  if(audio.readyState) audio.currentTime = ms/1000
  update()
}
seek.oninput = () => jump(Number(seek.value))
audio.ontimeupdate = update
audio.onloadedmetadata = () => {
  if(pendingTime) audio.currentTime=pendingTime/1000
  update()
}
function tick(){
  update()
  if(!audio.paused) frame = requestAnimationFrame(tick)
}
function playing(isPlaying){
  cancelAnimationFrame(frame)
  $('play').setAttribute('aria-label',isPlaying?'暂停试听':'播放示例')
  $('play').querySelector('path').setAttribute('d',isPlaying?'M5 4h5v16H5zM14 4h5v16h-5z':'M6 3l15 9-15 9z')
  if(isPlaying) tick()
}
audio.onplay = () => playing(true)
audio.onpause = () => playing(false)
audio.onended = update
const loading = loadTrack()
$('play').onclick = async () => {
  if(!audio.paused) return audio.pause()
  try{
    if(!audio.src){
      $('notice').textContent='正在加载示例音频…'
      await loading
    }
    if(audio.ended) jump(0)
    await audio.play()
    $('notice').textContent=''
  }catch{ $('notice').textContent = '音频未加载，请重试或下载 WAV。' }
}
function show(text, title, label){
  audio.pause()
  $('prompt').textContent = text
  $('dialog-title').textContent = title
  $('copy-all').textContent = label
  $('info').textContent = ''
  if(!$('dialog').open) $('dialog').showModal()
  $('prompt').scrollTop = 0
}
async function copy(text,output){
  try{
    await navigator.clipboard.writeText(text)
    output.textContent = '已复制'
    clearTimeout(output._timeout)
    output._timeout = setTimeout(()=>output.textContent='',2200)
  }catch{
    if(output===$('feedback')){
      $('request').select()
      output.textContent = '已选中，请手动复制'
    }else{
      if(!$('dialog').open) show(text,'单镜提示词','复制单镜')
      const range = document.createRange()
      range.selectNodeContents($('prompt'))
      const selection = getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      $('info').textContent = '已选中，请手动复制'
    }
  }
}
$('copy').onclick = () => copy(score.shots[active].prompt,$('notice'))
$('show').onclick = () => show(score.full,'整段提示词','复制整段')
$('close').onclick = () => $('dialog').close()
$('copy-all').onclick = () => copy($('prompt').textContent,$('info'))
update()

const modes = [
  ['MV 改编','参考 MV，可附角色图和人物关系','取原片 15 秒，保留亮相、转身、回头的顺序。图一是圆手主角，图二是姐姐。把场景换到早餐桌，精细手势交给姐姐，主角用双手托住物品。每条最多 5 秒。'],
  ['动作复刻','参考 MV，可附换角参考图','提取 15 秒原片的切点，保留主体的动作、方向、景别和完成时刻。只替换人物外形，给出逐镜提示词和剪辑帧表。超短镜头从较长回片裁取。'],
  ['剧情','音频，可附角色参考图','选出 15 秒高潮，按歌词语义写一段关于告别的竖屏分镜。人物先把车票攥紧，最后看着车开走。用同一个角色，分成三个 5 秒镜头。'],
  ['卡点','音频，可附角色参考图','选择低频最清晰的 15 秒，固定机位拍全身，让角色在浅水中跳舞。每个重音落在脚尖触水、站稳或转身结束的瞬间。忽略歌词语义。'],
  ['歌手','带人声的音频，可附歌手参考图','截取 15 秒人声清楚的段落，按实际分句写正面胸像。话筒低于下巴，写明双唇和下颌的变化，句尾用眼神收住。'],
  ['整曲 MV','完整音频，可附角色与场景参考图','编排整首歌。前奏从空站台开始，第一次副歌让两人擦肩，第二次让他们认出彼此。每条不超过 10 秒，检查道具和造型连续性，附整曲时间表与试听页。'],
  ['混剪','音频和至少两段待剪视频','用现有视频做 15 秒竖屏混剪。每两个鼓点考虑一次切换，优先保留完整动作。避免重复使用素材区间。请导出视频、剪辑清单和可调入点的时间线。']
]
let chosen = 0
const drafts = modes.map(([name,materials,request])=>'请使用音乐分镜（music-storyboard）处理以下需求。\n\n'+request+(name==='混剪'?'':'\n\n每条画面提示词独立计时，只写可见动作和镜头。另附对应配乐，有可校准的唱词时导出 SRT。'))
const saved = drafts.slice()
const choices = modes.map(([name],i)=>{
  const b = document.createElement('button')
  b.textContent=name
  b.onclick=()=>select(i)
  $('modes').append(b)
  return b
})
function select(i){
  chosen=i
  choices.forEach((b,j)=>b.setAttribute('aria-pressed',String(j===i)))
  $('request').value=saved[i]
  $('materials').textContent='准备素材　'+modes[i][1]
  $('feedback').textContent=''
}
$('request').oninput=()=>saved[chosen]=$('request').value
$('reset').onclick=()=>{saved[chosen]=drafts[chosen];select(chosen)}
$('copy-brief').onclick=()=>copy($('request').value,$('feedback'))
select(0)
if('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches){
  const brief=$('brief')
  brief.classList.add('pending')
  const observer=new IntersectionObserver(entries=>{
    if(entries[0].isIntersecting){
      brief.classList.replace('pending','visible')
      observer.disconnect()
    }
  })
  observer.observe(brief)
}

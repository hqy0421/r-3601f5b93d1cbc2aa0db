import { badge,button,call,clock,el,href,input,label,list,message,number,panel,row,stamp,svg,table } from './class-controls.js';

function currentDay() {
  const date=new Date();
  date.setMinutes(date.getMinutes()-date.getTimezoneOffset());
  return date.toISOString().slice(0,10);
}

function paint(model){
  const width=760,height=365;
  const grid=svg('svg',{viewBox:[0,0,width,height].join(' '),'aria-label':'教室课堂时段周图',role:'img',class:'class-figure'});
  const columns=model.days.length,step=(width-110)/columns;
  const list=model.days.flatMap(day=>day.schedule);
  const start=Math.min(540,...list.map(item=>item.start));
  const stop=Math.max(1080,...list.map(item=>item.end));
  const y=clockMinute=>28+clockMinuteToRatio(clockMinute)*(height-66);
  function clockMinuteToRatio(value){return (value-start)/(stop-start);}
  for(let line=0;line<=6;line++){
    const moment=Math.round(start+(stop-start)*line/6);
    const py=y(moment);
    grid.append(svg('line',{x1:67,x2:width-20,y1:py,y2:py,stroke:'#c9d9ca'}),
      svg('text',{x:57,y:py+4,'text-anchor':'end',fill:'#4b6f5c'},clock(moment)));
  }
  const paint=['#4f8b71','#8ea477','#a56851','#6c8d9f','#b09268'];
  model.days.forEach((day,index)=>{
    const x=68+index*step;
    grid.append(svg('line',{x1:x,x2:x,y1:18,y2:height-37,stroke:'#d6e1d2'}),
      svg('text',{x:x+step/2,y:height-14,'text-anchor':'middle',fill:'#4d705e'},day.day.slice(5)));
    const rooms=Array.from(new Set(day.schedule.map(entry=>entry.room)));
    for(const entry of day.schedule){
      const lane=rooms.indexOf(entry.room);
      const range=step/Math.max(1,rooms.length);
      const h=y(entry.end)-y(entry.start);
      const rect=svg('rect',{x:x+lane*range+3,y:y(entry.start),width:Math.max(3,range-5),height:Math.max(h,1),
        fill:paint[lane%paint.length],rx:3});
      rect.append(svg('title',{},entry.title+' · '+entry.room+' · '+clock(entry.start)+'–'+clock(entry.end)));
      grid.append(rect);
      if(range>=43 && h>=15)grid.append(svg('text',{x:x+lane*range+5,y:y(entry.start)+12,fill:'#fffdf0'},
        entry.title.length>5?entry.title.slice(0,5)+'…':entry.title));
    }
  });
  return grid;
}

export async function weeklyDesk(root,context){
  const date=input('date',currentDay(),{required:''});
  const room=list([['','全部教室']]);
  const form=el('form'),summary=el('div'),picture=el('div'),listed=el('div'),tables=el('div'),download=el('div');
  const notice=el('p',null,{role:'status'});
  const inspection=el('div');
  const go=el('button','查看本周规划',{type:'submit',class:'primary'});
  const previous=button('上一周',()=>step(-7));
  const next=button('下一周',()=>step(7));
  form.append(row(label('一周中的任意日期',date),label('选教室',room),go,previous,next));
  root.replaceChildren(panel('教师和教室周计划',form,notice,summary,picture,download),
    panel('逐日时段安排',listed,inspection),panel('教室占用时长',tables));
  let version=0,inspecting=0;
  function step(days){
    const view=new Date(date.value+'T12:00:00Z');
    if(!Number.isFinite(+view))return;
    view.setUTCDate(view.getUTCDate()+days);
    date.value=view.toISOString().slice(0,10);
    room.value='';
    load();
  }
  function show(work,qs){
    const values=[['','全部教室'],...work.choices.map(value=>[value,value])];
    const current=room.value;
    room.replaceChildren(...values.map(([value,label])=>el('option',label,{value})));
    if(values.some(([value])=>value===current))room.value=current;
    summary.replaceChildren(row(badge('周区间',work.start+'–'+work.end),badge('课次',work.classes),
      badge('合计占用',number(work.minutes/60,2)+' h')));
    picture.replaceChildren(paint(work));
    download.replaceChildren(row(href('下载可打印课堂周表','/week.html?'+qs,'stagevocab-classroom-week.html'),
      href('下载教室使用 CSV','/week.csv?'+qs,'stagevocab-room-usage.csv')));
    inspection.replaceChildren();
    inspecting++;
    const details=work.days.flatMap(day=>day.schedule.map(shift=>[day.day,shift.room,shift.teacher,
      clock(shift.start)+'–'+clock(shift.end),button(shift.title,()=>inspect(shift.id)),shift.steps,shift.version]));
    listed.replaceChildren(table(['日期','教室','教师','时段','课堂','活动数','版次'],details));
    const rooms=work.rooms.map(item=>[item.room,item.classes,item.minutes,item.teachers.join('、')]);
    tables.replaceChildren(table(['教室','已存课次','占用分钟','教师'],rooms));
  }
  async function inspect(id) {
    const ticket=++inspecting;
    const endpoint='/lessons/'+encodeURIComponent(id);
    inspection.replaceChildren(el('p','读取这堂课的已保存安排…',{role:'status'}));
    try {
      const result=await call(endpoint);
      if(ticket!==inspecting||!context.alive())return;
      const outline=result.outline;
      const rows=outline.rows.map(activity=>[
        activity.title,activity.kind,stamp(activity.from_ms),stamp(activity.to_ms),
        activity.recording?'第 '+(activity.recording.start+1)+'–'+activity.recording.stop+' 帧':'—',
      ]);
      inspection.replaceChildren(panel(result.data.name,
        row(badge('教室',result.data.room),badge('教师',result.data.teacher),badge('已保存版',result.version)),
        table(['活动','类别','课内开始','课内结束','原始动作'],rows),
        row(href('下载课次流程单',endpoint+'/schedule.html',id+'.html'),
          href('下载该课日历',endpoint+'/calendar.ics',id+'.ics'))));
    } catch(error) {
      if(ticket===inspecting&&context.alive())
        inspection.replaceChildren(el('p',error.message,{role:'status',class:'error'}));
    }
  }
  async function load(){
    const ticket=++version;
    go.disabled=true;
    const qs=new URLSearchParams({date:date.value,room:room.value});
    try{
      const data=await call('/week?'+qs);
      if(ticket!==version||!context.alive())return;
      show(data,qs);
      message(notice,'按已保存的课堂安排汇总。');
    }catch(error){if(ticket===version&&context.alive())message(notice,error.message,true);}
    finally{if(ticket===version)go.disabled=false;}
  }
  room.addEventListener('change',load);
  form.addEventListener('submit',event=>{event.preventDefault();load();});
  await load();
}

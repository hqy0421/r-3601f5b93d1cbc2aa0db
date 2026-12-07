import { badge,button,call,clock,download,edit,el,href,idFor,input,label,list,media,message,number,panel,row,stamp,table } from './class-controls.js';
import { bounds,portrait } from './class-portraits.js';

const durations={start:'start',end:'end'};

function timeField(record,key,title) {
  const time=input('text',clock(record[key]),{maxlength:5,placeholder:'09:30'});
  time.setAttribute('aria-label',title);
  time.addEventListener('input',()=>{
    const found=/^(\d\d):(\d\d)$/.exec(time.value);
    const h=found?Number(found[1]):NaN;
    const m=found?Number(found[2]):NaN;
    record[key]=(h<24&&m<60||h===24&&!m) ? h*60+m : null;
  });
  return label(title,time);
}

function lessonLabels(slot) {
  return [slot.title,slot.date,clock(slot.start)+'–'+clock(slot.end),slot.room,slot.teacher,slot.steps,slot.version];
}

function flow(rows) {
  return rows.map(item=>{
    const where=item.recording;
    return [item.title,stamp(item.from_ms),stamp(item.to_ms),item.kind,
      where?'第 '+(where.start+1)+'–'+where.stop+' 帧':'—',
      number(item.play_ms/1000)+' s',item.over?'已超时':'在课堂内',item.note];
  });
}

export async function outlineDesk(root,context) {
  const found=await call('/lessons');
  if(!context.alive())return;
  const editor=el('div'),book=el('div'),summary=el('div'),delivery=el('div'),listArea=el('div'),preview=el('div');
  const note=el('p',null,{role:'status'});
  const search=input('search','',{maxlength:60,placeholder:'按主题、教室或教师'});
  const code=input('text','',{maxlength:32,placeholder:'例如 rehearsal-a'});
  const readPath='/lessons';
  let draft=structuredClone(context.defaults.outline);
  let currentId='',revision=0,ticket=0,inspecting=0,view=null;
  const hours=el('div');
  const userData=el('div');
  const shown=el('div');
  const openFile=button('核对课堂流程',()=>perform(false));
  const persist=button('保存课堂流程',()=>perform(true),'primary');
  const allActivity=context.defaults.activities.map(value=>[value,value]);
  const phases=[['','整段源片'],...context.defaults.phases.map(value=>[value,value])];
  const sources=[['','无示范片段'],...context.catalog.map(clip=>[clip.id,clip.labels?.title||clip.id.slice(0,8)])];
  const reset=button('新建一堂课',()=>{
    code.value='';
    currentId='';
    revision=0;
    draft=structuredClone(context.defaults.outline);
    view=null;
    showEditor();
    preview.replaceChildren();
    delivery.replaceChildren(row(paper,cues));
    message(note,'已开始一份新的课堂流程。');
  });
  const paper=button('下载当前流程单',async()=>{
    try{
      const result=await call('/lessons/print',draft,'blob');
      if(context.alive())download(result,'stagevocab-outline.html');
    }catch(error){if(context.alive())message(note,error.message,true);}
  });

  const cues=button('下载教师顺序提示卡',async()=>{
    cues.disabled=true;
    try {
      const result=await call('/lessons/cue-cards',draft,'blob');
      if(context.alive())download(result,'stagevocab-teacher-cues.html');
    }catch(error){if(context.alive())message(note,error.message,true);}
    finally{cues.disabled=false;}
  });

  function editList() {
    const steps=draft.items;
    const values=steps.map((step,index)=>{
      const up=button('上移 '+step.id,()=>{
        if(index>0){[steps[index-1],steps[index]]=[steps[index],steps[index-1]];editList();}
      });
      const remove=button('移除 '+step.id,()=>{steps.splice(index,1);editList();});
      return [index+1,edit(step,'title',step.id+' 活动标题',{inline:true,limit:58}),
        edit(step,'kind',step.id+' 活动类别',{inline:true,options:allActivity}),
        edit(step,'clip',step.id+' 动作源片',{inline:true,options:sources}),
        edit(step,'phase',step.id+' 动作阶段',{inline:true,options:phases}),
        edit(step,'repeats',step.id+' 重复几轮',{inline:true,type:'number',step:1,min:1,max:12}),
        edit(step,'minutes',step.id+' 留出分钟',{inline:true,type:'number',step:1,min:0,max:50}),
        edit(step,'note',step.id+' 提示',{inline:true,limit:130}),row(up,remove)];
    });
    listArea.replaceChildren(table(['顺序','活动','类别','选定源片','阶段','播几轮','活动预留分钟','课堂提醒','操作'],values));
  }

  function showEditor(){
    hours.replaceChildren(row(timeField(draft,durations.start,'开课时间'),timeField(draft,durations.end,'结束时间')));
    userData.replaceChildren(row(edit(draft,'name','课堂主题',{limit:70}),edit(draft,'date','日期',{type:'date'}),
      edit(draft,'room','使用教室',{limit:55}),edit(draft,'teacher','任课教师',{limit:58})));
    editList();
  }

  async function newest(value='') {
    const result=await call(readPath+'?'+new URLSearchParams({q:value}));
    if(context.alive())drawSaved(result.rows);
  }
  function drawSaved(records){
    book.replaceChildren(table(['主题','日期','时段','教室','教师','活动数','保存版','打开'],records.map(item=>[
      ...lessonLabels(item),button('打开 '+item.id,()=>readLesson(item.id)),
    ]),'没有保存过与这些条件对应的课堂。'));
  }

  function display(result) {
    view=result;
    const info=row(badge('活动数量',view.rows.length),badge('播片时间',number(view.motion_ms/1000,2)+' 秒'),
      badge('安排到',stamp(view.through_ms)),badge('超出结束时间',number(view.over/1000,1)+' 秒'));
    const detail=view.rows.filter(item=>item.recording).map(item=>button('核对 '+item.title,()=>showFrames(item)));
    summary.replaceChildren(info,table(['活动','开始','完成','类别','实际示范帧段','播片','时间判断','提醒'],flow(view.rows)),
      row(...detail));
  }
  async function showFrames(item) {
    const number_=++inspecting;
    if(!item.recording)return;
    const source=item.recording;
    try {
      const clip=await media(source.clip);
      if(!context.alive()||number_!==inspecting)return;
      const point=input('range',source.start,{min:source.start,max:source.stop-1,step:1});
      const statement=el('output');
      const plot=el('div');
      const extent=bounds(clip.frames);
      function show(){
        const at=point.valueAsNumber;
        statement.value='原始第 '+(at+1)+' 帧 · '+clip.frames[at].at+' ms';
        plot.replaceChildren(portrait(clip.frames[at],extent));
      }
      point.addEventListener('input',show);
      preview.replaceChildren(panel(item.title,row(label('检查选定段中的帧',point),statement),plot));
      show();
    }catch(error){if(context.alive()&&number_===inspecting)message(note,error.message,true);}
  }
  async function readLesson(id){
    const turn=++ticket;
    try{
      const record=await call(readPath+'/'+encodeURIComponent(id));
      if(!context.alive()||turn!==ticket)return;
      currentId=record.id;
      revision=record.version;
      code.value=currentId;
      draft=record.data;
      inspecting++;
      preview.replaceChildren();
      showEditor();
      display(record.outline);
      exports();
      message(note,'已打开第 '+revision+' 版课堂安排。');
    }catch(error){if(context.alive()&&turn===ticket)message(note,error.message,true);}
  }

  function exports() {
    delivery.replaceChildren(row(paper,cues,href('下载已保存课堂单',readPath+'/'+currentId+'/schedule.html','stagevocab-lesson.html'),
      href('下载已保存课次日历',readPath+'/'+currentId+'/calendar.ics','stagevocab-lesson.ics')));
  }
  async function perform(saved) {
    const turn=++ticket;
    persist.disabled=openFile.disabled=true;
    try{
      const identity=code.value.trim();
      const result=await (saved?call(readPath,{id:identity,version:identity===currentId?revision:0,data:draft})
        : call(readPath+'/preview',draft));
      if(!context.alive()||turn!==ticket)return;
      display(saved?result.outline:result);
      if(saved){
        revision=result.version;
        currentId=result.id;
        exports();
        await newest(search.value);
      }
      if(context.alive())message(note,saved?'课堂流程第 '+revision+' 版已保存。':'已按当前试片的原始段时长核对。');
    }catch(error){if(context.alive()&&turn===ticket)message(note,error.message,true);}
    finally{persist.disabled=openFile.disabled=false;}
  }
  const create=button('添加课堂活动',()=>{
    if(draft.items.length>=35)return;
    const id=idFor('activity-',draft.items);
    draft.items.push({id,title:'课堂交流',kind:'口头讨论',clip:'',phase:'',repeats:1,minutes:4,note:''});
    editList();
  });
  const find=button('筛选课程',async()=>{
    try{await newest(search.value);}catch(error){if(context.alive())message(note,error.message,true);}
  });
  editor.append(userData,hours,row(label('课堂编号',code),create,openFile,persist),listArea,note);
  delivery.replaceChildren(row(paper,cues));
  root.replaceChildren(panel('已保存课堂',row(label('检索',search),find,reset),book),
    panel('当前课堂流程',editor),panel('核对时序和出页',summary,delivery,preview));
  drawSaved(found.rows);
  showEditor();
  perform(false);
}

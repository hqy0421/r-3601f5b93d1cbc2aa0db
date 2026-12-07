import { badge,button,call,download,el,input,label,list,message,number,panel,row,table } from './class-controls.js';
import { cadencePlot,jointNames,portrait } from './class-portraits.js';

const categories=['机位','姿态','录制','课堂'];

export async function timelineDesk(root,context) {
  const base='/clips/'+context.clipId;
  const [clip,start,remarks]=await Promise.all([context.clip(),call(base+'/timeline'),call(base+'/remark')]);
  if(!context.alive())return;
  const model={...context.defaults.capture};
  const settings=el('form');
  const apply=el('button','核对采集参数',{type:'submit',class:'primary'});
  const step=input('number',model.stride,{min:1,max:120,step:1,required:''});
  const gaps=input('number',model.gap_factor,{min:1.1,max:20,step:.05,required:''});
  const shoulders=input('number',model.shoulder_change,{min:.05,max:2,step:.05,required:''});
  const motion=input('number',model.max_span,{min:.15,max:10,step:.05,required:''});
  const notice=el('p',null,{role:'status'});
  const summary=el('div'),findings=el('div'),chart=el('div'),fig=el('div'),stats=el('div');
  const samples=el('div');
  const filter=list([['all','所有异常'],['不等间隔','不等间隔'],['肩宽突变','肩宽突变'],['左腕跳动','左腕跳动'],['右腕跳动','右腕跳动']]);
  const pick=list(Object.entries(jointNames).map(([key,word])=>[key,word]),'right_wrist');
  const position=input('range',0,{min:0,max:clip.frames.length-1,step:1});
  const read=el('output');
  const help=el('p',null,{role:'status'});
  let data=start,notes=remarks.notes,active=0,seen=0,reading=0;
  const noteForm=el('form');
  const category=list(categories.map(value=>[value,value]));
  const writer=input('text','',{required:'',maxlength:48});
  const noteText=input('text','',{required:'',maxlength:160,placeholder:'描述这帧的可观察现象'});
  const save=el('button','记下当前帧',{type:'submit'});
  const reviewer=input('text','',{maxlength:48});
  const noteList=el('div');
  const noteStats=el('div');
  const exportButton=button('下载可打印采集单',async()=>{
    try {
      const file=await call(base+'/capture.html',data.config,'blob');
      if(context.alive())download(file,'stagevocab-capture.html');
    }catch(error){message(notice,error.message,true);}
  });

  const collectionStart=input('number',1,{min:1,max:clip.frames.length,step:1});
  const collectionStop=input('number',clip.frames.length,{min:1,max:clip.frames.length,step:1});
  const collectionJoint=list([['','所有关节'],...Object.entries(jointNames).map(([key,title])=>[key,title])]);
  const saveCoordinates=button('下载关节坐标 CSV',async()=>{
    saveCoordinates.disabled=true;
    try {
      const selection={start:collectionStart.valueAsNumber-1,stop:collectionStop.valueAsNumber,joint:collectionJoint.value};
      const report=await call(base+'/coordinates',selection,'blob');
      if(context.alive())download(report,'stagevocab-coordinate-readings.csv');
    }catch(error){if(context.alive())message(help,error.message,true);}
    finally{saveCoordinates.disabled=false;}
  });
  const timeCodeRows=row(label('导出起始原帧',collectionStart),label('导出末尾原帧',collectionStop),
    label('坐标导出范围',collectionJoint),saveCoordinates);
  settings.append(row(label('每隔多少帧展示',step),label('间隔倍数',gaps),label('肩宽变化比例',shoulders),
    label('相邻腕位步长上限',motion),apply,exportButton));
  noteForm.append(row(label('备注类别',category),label('记录人',writer),label('逐帧说明',noteText),save));
  root.replaceChildren(panel('源片采集质量',settings,notice,summary,chart,findings),
    panel('逐帧核对',row(label('定位帧',position),label('标记关节',pick),read),fig,stats,timeCodeRows,help,samples),
    panel('课堂逐帧备注',noteForm,noteStats,row(label('填复核人',reviewer)),noteList));

  function drawNotes() {
    const open=notes.filter(item=>!item.reviewed).length;
    noteStats.replaceChildren(row(badge('全部备注',notes.length),badge('待复核',open)));
    noteList.replaceChildren(table(['原片帧','时间 ms','类别','记录人','说明','复核'],notes.map(item=>[
      button('第 '+(item.frame+1)+' 帧',()=>seek(item.frame)),item.at,item.category,item.author,item.text,
      item.reviewed?item.reviewed.by+' 已复核':button('标为复核',async()=>{
        try {
          if(!reviewer.value.trim())throw new Error('先填写复核人。');
          await call(base+'/remark-review',{id:item.id,by:reviewer.value});
          const latest=await call(base+'/remark');
          if(context.alive()){notes=latest.notes;drawNotes();message(help,'逐帧备注已复核。');}
        }catch(error){if(context.alive())message(help,error.message,true);}
      }),
    ])));
  }

  function drawReport() {
    const d=data.timing;
    const top=row(badge('帧数',data.frame_count),badge('采集时长',d.duration+' ms'),
      badge('中位间隔',number(d.median)+' ms'),badge('估算帧率',number(d.cadence,2)+' fps'),badge('需复核读数',data.flags.length));
    summary.replaceChildren(top);
    const choices=data.flags.filter(item=>filter.value==='all'||item.kind===filter.value);
    findings.replaceChildren(row(label('异常筛选',filter)),table(['帧','时间 ms','发现','读数','上限','单位'],choices.map(item=>[
      button('第 '+(item.frame+1)+' 帧',()=>seek(item.frame)),item.at,item.kind,number(item.actual),number(item.limit),item.unit,
    ]),'按当前条件未发现需复核的采集读数。'));
    samples.replaceChildren(table(['帧','时间 ms','所属阶段','肩宽','左肘 °','右肘 °','提醒'],data.samples.map(item=>[
      button('第 '+(item.index+1)+' 帧',()=>seek(item.index)),item.at,item.phase,number(item.scale),
      number(item.left_angle,1),number(item.right_angle,1),item.flags.join('、')||'—',
    ])));
    chart.replaceChildren(cadencePlot(data,clip.frames[active].at));
  }

  let timer;
  function seek(index) {
    active=index;
    position.value=index;
    const frame=clip.frames[index];
    read.textContent='第 '+(index+1)+' 帧 · '+frame.at+' ms';
    fig.replaceChildren(portrait(frame,data.bounds,pick.value));
    chart.replaceChildren(cadencePlot(data,frame.at));
    clearTimeout(timer);
    const serial=++reading;
    timer=setTimeout(async()=>{
      try{
        const result=await call(base+'/frame',{index});
        if(!context.alive()||serial!==reading)return;
        const rows=result.joints.map(joint=>[jointNames[joint.id],number(joint.x),number(joint.y),number(joint.body_x),number(joint.body_y)]);
        stats.replaceChildren(table(['关节','画面 x','画面 y','肩宽归一 x','肩宽归一 y'],rows));
      }catch(error){if(context.alive()&&serial===reading)message(help,error.message,true);}
    },65);
  }

  position.addEventListener('input',()=>seek(position.valueAsNumber));
  pick.addEventListener('change',()=>seek(active));
  filter.addEventListener('change',drawReport);
  settings.addEventListener('submit',async event=>{
    event.preventDefault();
    const mark=++seen;
    const config={stride:step.valueAsNumber,gap_factor:gaps.valueAsNumber,
      shoulder_change:shoulders.valueAsNumber,max_span:motion.valueAsNumber};
    try {
      const update=await call(base+'/timeline',config);
      if(!context.alive()||seen!==mark)return;
      data=update;
      drawReport();
      message(notice,'已核对原片时间和坐标。');
    }catch(error){if(context.alive()&&seen===mark)message(notice,error.message,true);}
  });
  noteForm.addEventListener('submit',async event=>{
    event.preventDefault();
    save.disabled=true;
    try{
      const answer=await call(base+'/remark',{frame:active,category:category.value,author:writer.value,text:noteText.value});
      if(context.alive()){
        notes.push(answer);
        drawNotes();
        noteText.value='';
        message(help,'已保存第 '+(answer.frame+1)+' 帧的课堂备注。');
      }
    }catch(error){if(context.alive())message(help,error.message,true);}
    finally{save.disabled=false;}
  });
  drawReport();
  drawNotes();
  seek(0);
}

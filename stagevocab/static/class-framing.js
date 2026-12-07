import { badge,button,call,download,edit,el,input,label,message,number,panel,row,svg,table } from './class-controls.js';
import { jointNames } from './class-portraits.js';

const ink={left_shoulder:'#4f8771',right_shoulder:'#4f8771',left_elbow:'#628ab2',right_elbow:'#628ab2',
  left_wrist:'#386957',right_wrist:'#a36048',hip:'#667259'};

function plot(frame,model,active) {
  const camera=model.box;
  const [x,y,right,bottom]=model.extent;
  const scale=Math.min(660/Math.max(1,right-x,camera.width),320/Math.max(1,bottom-y,camera.height));
  const left=Math.min(camera.left,x),top=Math.min(camera.top,y);
  const x2=Math.max(camera.left+camera.width,right),y2=Math.max(camera.top+camera.height,bottom);
  const breadth=Math.max(690,(x2-left)*scale+58),height=Math.max(345,(y2-top)*scale+58);
  const shape=svg('svg',{viewBox:[0,0,breadth,height].join(' '),class:'class-figure','aria-label':'原始骨架坐标与拍摄框',role:'img'});
  const map=(a,b)=>[(a-left)*scale+25,(b-top)*scale+25];
  const [a,b]=map(camera.left,camera.top);
  shape.append(svg('rect',{x:a,y:b,width:camera.width*scale,height:camera.height*scale,fill:'#ebf0e4',stroke:'#527e68','stroke-width':2}));
  const edge=camera.margin*scale;
  if(edge)shape.append(svg('rect',{x:a+edge,y:b+edge,width:Math.max(0,camera.width*scale-2*edge),
    height:Math.max(0,camera.height*scale-2*edge),fill:'none',stroke:'#a17355','stroke-dasharray':'5 3'}));
  const bones=[['left_shoulder','right_shoulder'],['left_shoulder','hip'],['right_shoulder','hip'],
    ['left_shoulder','left_elbow'],['right_shoulder','right_elbow'],['left_elbow','left_wrist'],['right_elbow','right_wrist']];
  for(const [first,last] of bones) {
    const [x1,y1]=map(...frame.joints[first]),[x2,y2]=map(...frame.joints[last]);
    shape.append(svg('line',{x1,y1,x2,y2,stroke:ink[last],'stroke-width':3.6,'stroke-linecap':'round'}));
  }
  for(const [name,xy] of Object.entries(frame.joints)){
    const [cx,cy]=map(...xy);
    const warning=active?.points.find(mark=>mark.joint===name);
    const color=warning?.decision==='出框'?'#a24630':ink[name];
    const point=svg('circle',{cx,cy,r:warning?6.7:4.7,fill:color});
    point.append(svg('title',{},jointNames[name]+(warning?' · '+warning.decision:'')));
    shape.append(point);
    if(warning)shape.append(svg('text',{x:cx+10,y:cy-7,fill:color},jointNames[name]+' '+warning.decision));
  }
  return shape;
}

export async function cameraDesk(root,context) {
  const path='/clips/'+context.clipId+'/framing';
  const [defaults,clip]=await Promise.all([call(path),context.clip()]);
  if(!context.alive())return;
  const form=el('form');
  const config=structuredClone(defaults);
  const check=el('button','核对取景范围',{type:'submit',class:'primary'});
  const notice=el('p',null,{role:'status'});
  const contour=el('div'),summary=el('div'),qualities=el('div'),records=el('div');
  const slider=input('range',0,{min:0,max:clip.frames.length-1,step:1});
  const stamp=el('output');
  const hint=el('p',null,{role:'status'});
  let generation=0;
  let model=null;
  let lastQuery;
  const print=button('下载采集取景记录',async()=>{
    if(!lastQuery)return;
    try{
      const payload=await call(path+'-print',lastQuery,'blob');
      if(context.alive())download(payload,'stagevocab-framing.html');
    }catch(error){if(context.alive())message(notice,error.message,true);}
  });
  print.disabled=true;
  const fields=[
    edit(config,'label','取景名称',{limit:60}),
    edit(config,'left','左界 x',{type:'number',step:'any',min:-25000,max:25000}),
    edit(config,'top','上界 y',{type:'number',step:'any',min:-25000,max:25000}),
    edit(config,'width','取景宽度',{type:'number',step:'any',min:1,max:24000}),
    edit(config,'height','取景高度',{type:'number',step:'any',min:1,max:24000}),
    edit(config,'margin','安全边线',{type:'number',step:'any',min:0,max:12000}),
    edit(config,'stride','报表帧步长',{type:'number',step:1,min:1,max:50}),
  ];
  form.append(row(...fields,check,print),notice);
  root.replaceChildren(panel('画面取景框',form,summary),
    panel('原片关节与取景边界',row(label('原片帧',slider),stamp),hint,contour),
    panel('按关节及阶段检查',qualities),panel('跳到需要看的一帧',records));
  function draw(index){
    if(!model)return;
    slider.value=index;
    const frame=clip.frames[index];
    const found=model.samples.find(row=>row.index===index);
    const points=found?.points.map(item=>jointNames[item.joint]+' '+item.edge+item.decision)??[];
    stamp.textContent='第 '+(index+1)+' 帧 · '+frame.at+' ms';
    message(hint,points.join('、')||(found?'当前帧全部点位在框内。':'当前帧未列入取样表，骨架仍沿用原坐标。'));
    contour.replaceChildren(plot(frame,model,found));
  }
  function show(inspected){
    model=inspected;
    const groups=inspected.phases.map(item=>[item.name,item.frames,item.outside,item.near,
      item.first==null?'—':button('第 '+(item.first+1)+' 帧',()=>draw(item.first))]);
    const body=inspected.joints.map(item=>[jointNames[item.joint],item.outside,item.near,number(item.worst_clearance,3)]);
    const points=inspected.samples.filter(item=>item.points.length).map(item=>[
      button('第 '+(item.index+1)+' 帧',()=>draw(item.index)),item.at,item.outside,item.near,
      item.points.map(mark=>jointNames[mark.joint]+' · '+mark.edge).join('、')]);
    summary.replaceChildren(row(badge('全部原帧',inspected.count),badge('有点出框',inspected.outside),badge('有点近边',inspected.near)));
    qualities.replaceChildren(table(['阶段','帧数','出框帧','仅近边帧','首个出框'],groups),
      table(['关节','出框帧','近边帧','最近边界距离'],body));
    records.replaceChildren(table(['源片帧','时间 ms','出框关节数','近边关节数','位置'],points,'没有取景异常。'));
    draw(0);
  }
  slider.addEventListener('input',()=>draw(slider.valueAsNumber));
  form.addEventListener('input',()=>{generation++;lastQuery=null;print.disabled=true;});
  form.addEventListener('submit',async event=>{
    event.preventDefault();
    const turn=++generation;
    const parameters={...config};
    check.disabled=true;
    try{
      const response=await call(path,parameters);
      if(!context.alive()||turn!==generation)return;
      lastQuery=parameters;
      print.disabled=false;
      show(response);
      message(notice,'已按源片实际二维坐标核对取景范围。');
    }catch(error){if(context.alive()&&turn===generation)message(notice,error.message,true);}
    finally{check.disabled=false;}
  });
  form.requestSubmit(check);
}

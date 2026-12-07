import { el,svg,number } from './class-controls.js';

const bones=[['left_shoulder','right_shoulder'],['left_shoulder','hip'],['right_shoulder','hip'],
  ['left_shoulder','left_elbow'],['right_shoulder','right_elbow'],['left_elbow','left_wrist'],['right_elbow','right_wrist']];
export const jointNames={left_shoulder:'左肩',right_shoulder:'右肩',left_elbow:'左肘',
  right_elbow:'右肘',left_wrist:'左腕',right_wrist:'右腕',hip:'胯位'};

export function bounds(frames) {
  const all=frames.flatMap(frame=>Object.values(frame.joints));
  const xs=all.map(value=>value[0]),ys=all.map(value=>value[1]);
  return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
}

export function portrait(frame,extent,chosen) {
  const [left,top,right,bottom]=extent;
  const width=440,height=288;
  const scale=Math.min((width-80)/Math.max(1,right-left),(height-64)/Math.max(1,bottom-top));
  const map=([x,y])=>[width/2+(x-(left+right)/2)*scale,height/2+(y-(top+bottom)/2)*scale];
  const canvas=svg('svg',{viewBox:[0,0,width,height].join(' '),role:'img',
    'aria-label':'原片骨架 '+frame.at+' ms',class:'class-figure pose'});
  for(let x=25;x<width;x+=35)canvas.append(svg('line',{x1:x,x2:x,y1:10,y2:height-10,stroke:'#dce8dd'}));
  for(let y=25;y<height;y+=35)canvas.append(svg('line',{x1:15,x2:width-15,y1:y,y2:y,stroke:'#dce8dd'}));
  for(const [a,b] of bones) {
    const [x1,y1]=map(frame.joints[a]),[x2,y2]=map(frame.joints[b]);
    canvas.append(svg('line',{x1,y1,x2,y2,stroke:b==='right_wrist'?'#ae6a42':'#537f73','stroke-width':5,'stroke-linecap':'round'}));
  }
  for(const [name,pair] of Object.entries(frame.joints)) {
    const [cx,cy]=map(pair);
    const active=name===chosen;
    const mark=svg('circle',{cx,cy,r:active?8:5,fill:active?'#ab583c':'#386452'});
    mark.append(svg('title',{},jointNames[name]+': '+pair.map(x=>number(x,3)).join(', ')));
    canvas.append(mark);
    if(active)canvas.append(svg('text',{x:cx+13,y:cy-7,fill:'#48574e'},jointNames[name]));
  }
  return canvas;
}

export function frameSheet(clip,indices) {
  const extent=bounds(clip.frames);
  const strip=el('div',null,{class:'class-frame-strip'});
  for(const index of indices) {
    const frame=clip.frames[index];
    if(!frame)continue;
    const block=el('figure');
    block.append(portrait(frame,extent),el('figcaption','第 '+(index+1)+' 帧 · '+frame.at+' ms'));
    strip.append(block);
  }
  return strip;
}

export function cadencePlot(data,chosen) {
  const width=680,height=230;
  const graph=svg('svg',{viewBox:[0,0,width,height].join(' '),role:'img',class:'class-figure','aria-label':'采集时间分布'});
  const max=Math.max(1,...data.bins.map(item=>item.points));
  const low=39,space=(width-66)/Math.max(1,data.bins.length);
  const base=height-34;
  const amplitude=(height-57)/max;
  for(let step=0;step<=4;step++) {
    const position=base-amplitude*max*step/4;
    graph.append(svg('line',{x1:low,x2:width-24,y1:position,y2:position,stroke:'#cddacb'}),
      svg('text',{x:low-6,y:position+4,'text-anchor':'end',fill:'#607260'},number(max*step/4,1)));
  }
  const range=data.bins[0]&&[data.bins[0].start,data.bins.at(-1).end];
  data.bins.forEach((part,index)=>{
    const x=low+space*index+2.5;
    const h=part.points*amplitude;
    const ink=part.warnings?'#a7644a':part.start<=chosen&&part.end>=chosen?'#437b69':'#81a28b';
    const rect=svg('rect',{x,y:base-h,width:Math.max(1,space-4),height:h,fill:ink});
    rect.append(svg('title',{},number(part.start,2)+'–'+number(part.end,2)+' ms · '+part.points+' 帧'));
    graph.append(rect);
    if(index%Math.max(1,Math.ceil(data.bins.length/6))===0)
      graph.append(svg('text',{x,y:height-11,fill:'#607260'},number(part.start,1)+' ms'));
  });
  if(range)graph.append(svg('text',{x:width-24,y:15,'text-anchor':'end',fill:'#526a59'},data.frame_count+' 帧'));
  return graph;
}

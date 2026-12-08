import {createSocket} from 'node:dgram';
import {pathToFileURL} from 'node:url';

const actionId='io.sunny4lab.pulselighting.preview';
function oscString(value) {
    const bytes=Buffer.from(value+'\0','ascii');
    return Buffer.concat([bytes,Buffer.alloc((4-bytes.length%4)%4)]);
}
function integer(value,base,minimum,maximum) {
    if (value===undefined || value==='') return base;
    if (!['string','number'].includes(typeof value) || !/^\d+$/.test(String(value))) throw Error('Invalid setting');
    const result=Number(value);
    if (!Number.isSafeInteger(result) || result<minimum || result>maximum) throw Error('Setting out of range');
    return result;
}
export function command(settings={}) {
    const mode=settings.mode??'cue';
    const port=integer(settings.port,9010,1024,65535);
    let address;
    if (mode==='cue') address='/pulse/cue/'+integer(settings.bank,1,1,9999)+'/'+integer(settings.slot,1,1,10);
    else if (mode==='master') address='/pulse/master/'+integer(settings.master,100,0,100);
    else if (mode==='blackout') address='/pulse/blackout';
    else throw Error('Unsupported preview action');
    return {port,packet:Buffer.concat([oscString(address),oscString(',')])};
}
export function start(args,{Socket=WebSocket,create=createSocket}={}) {
    const values=new Map();
    for(let i=0;i<args.length-1;i++) if(args[i].startsWith('-')) values.set(args[i],args[i+1]);
    const port=integer(values.get('-port'),null,1,65535);
    const registration=values.get('-registerEvent');
    const uuid=values.get('-pluginUUID');
    if (!port||!registration||!uuid) throw Error('Launch through Stream Deck');
    const socket=new Socket('ws://127.0.0.1:'+port);
    const udp=create('udp4');
    const alert=context=>{
        if(socket.readyState===1) socket.send(JSON.stringify({event:'showAlert',context}));
    };
    udp.on('error',()=>{});
    socket.addEventListener('open',()=>socket.send(JSON.stringify({event:registration,uuid})));
    socket.addEventListener('message',event=>{
        let message;
        try {message=JSON.parse(event.data);} catch {return;}
        if (message?.event!=='keyDown'||message.action!==actionId||typeof message.context!=='string') return;
        try {
            const control=command(message.payload?.settings);
            udp.send(control.packet,control.port,'127.0.0.1',error=>{if(error) alert(message.context);});
        } catch {alert(message.context);}
    });
    socket.addEventListener('close',()=>{try {udp.close();} catch {}});
    return socket;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) start(process.argv.slice(2));

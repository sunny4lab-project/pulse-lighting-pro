import {once} from 'node:events';
import {createSocket} from 'node:dgram';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {command,start} from './io.sunny4lab.pulselighting.sdPlugin/plugin.mjs';

test('bounded preview settings',()=>{
    assert.match(command({mode:'cue',bank:2,slot:9}).packet.toString(),/^\/pulse\/cue\/2\/9\0/);
    assert.throws(()=>command({mode:'arm'}));
    assert.throws(()=>command({mode:'cue',slot:11}));
    assert.throws(()=>command({mode:'master',master:101}));
});

test('native host registration and keypad event reach real loopback UDP',async()=>{
    class Host extends EventTarget {
        sent=[];
        readyState=1;
        constructor(url){super();this.url=url;}
        send(payload){this.sent.push(JSON.parse(payload));}
    }
    const listener=createSocket('udp4');
    listener.bind(0,'127.0.0.1');
    await once(listener,'listening');
    const host=start(['-port','15320','-registerEvent','registerPlugin','-pluginUUID','fake'],{Socket:Host});
    try{
        host.dispatchEvent(new Event('open'));
        assert.equal(host.url,'ws://127.0.0.1:15320');
        assert.deepEqual(host.sent,[{event:'registerPlugin',uuid:'fake'}]);
        const message=once(listener,'message');
        host.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({event:'keyDown',
            action:'io.sunny4lab.pulselighting.preview',context:'key',
            payload:{settings:{mode:'blackout',port:listener.address().port}}})}));
        const [packet,sender]=await message;
        assert.match(packet.toString(),/^\/pulse\/blackout\0+,\0/);
        assert.equal(sender.address,'127.0.0.1');
    } finally {
        host.dispatchEvent(new Event('close'));
        listener.close();
    }
});

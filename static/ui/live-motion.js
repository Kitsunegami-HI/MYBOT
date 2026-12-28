// Shared by the studio and OBS. Targets are relative to the rig's shoulders,
// in units of the individual arm's reach. Preserve tracking and the base animation.
export function createLiveMotion(vrm, THREE, preview = false) {
  const {Vector3: V, Quaternion: Q, Euler, Matrix4} = THREE;
  const bone = name => vrm.humanoid.getNormalizedBoneNode(name);
  const pos = node => node.getWorldPosition(new V());
  const clamp = (x,a=0,b=1) => Math.max(a,Math.min(b,x));
  const ease = t => { t = clamp(t); return t*t*(3-2*t); };
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const smooth = (rate,dt) => 1 - Math.exp(-rate*dt);
  const shapes = [], state = {}, saved = [], faceSaved = [];
  const previewWeights = new Map();
  const trackedBones = new Map(), trackedFace = new Map();
  vrm.scene.traverse(obj => {
    if (obj.morphTargetDictionary?.eyelid_down != null) shapes.push(obj);
  });
  const arms = ['left','right'].map((side,i) => {
    const upper = bone(side+'UpperArm'), lower = bone(side+'LowerArm'), hand = bone(side+'Hand');
    if (!(upper && lower && hand)) return null;
    const fingers = ['Index','Middle','Ring','Little'].map(f =>
      ['Proximal','Intermediate','Distal'].map(j => bone(side+f+j)));
    const thumb = ['Metacarpal','Proximal','Distal'].map(j => bone(side+'Thumb'+j));
    return {upper,lower,hand,fingers,thumb,side,i,axis:Math.sign(lower.position.x)||1,
            wrist:new V(), direction:new V(), palm:new V(), ready:false};
  }).filter(Boolean);

  // Restore the underlying pose *before* sampling the next VRMA frame.
  function restore() {
    for (const [node,q] of saved) node.quaternion.copy(q);
    for (const [mesh,i,value] of faceSaved) mesh.morphTargetInfluences[i] = value;
    for (const [name,value] of previewWeights) vrm.expressionManager.setValue(name,value);
    previewWeights.clear();
    saved.length = faceSaved.length = 0;
  }
  // Packets arrive between render frames. Undo the overlay before recording the
  // base pose, so the next restore cannot overwrite the incoming Unity rotation.
  function trackBone(node, rotation) {
    if (!node || !Array.isArray(rotation) || rotation.length !== 4 || !rotation.every(Number.isFinite)) return false;
    const [x,y,z,w] = rotation;
    restore();
    if (preview && !trackedBones.has(node)) trackedBones.set(node,node.quaternion.clone());
    node.quaternion.set(x,-y,-z,w).normalize();
    return true;
  }
  function trackFace(name, weight) {
    restore();
    if (!trackedFace.has(name)) trackedFace.set(name,vrm.expressionManager.getValue(name) ?? 0);
    vrm.expressionManager.setValue(name, weight);
  }
  function releaseTracking(lips) {
    // The embedded viewer has no mixer to rebuild the base pose after signal loss.
    for (const [node,q] of trackedBones) node.quaternion.copy(q);
    for (const [name,value] of trackedFace) {
      if (lips && ['aa','ih','ou','ee','oh'].includes(name)) continue;
      vrm.expressionManager.setValue(name,value);
    }
    trackedBones.clear();
    trackedFace.clear();
  }
  let t = 0, started = 0, lastCue = -1, cue = {}, active = false, mix = 0;
  let nextLook = 0, lookX = 0, lookY = 0, nextBlink = 2, blinkStart = -1;
  let expression = {}, variation = 0, presence = {};
  const energy = {wave:1, laugh:.92, shy:.62, nod:.64, surprise:1, no:.6,
                  care:.42, present:.72, read:.34, think:.45, listen:.3};
  function accept(data) {
    // Attention evolves between turns without restarting the arm or phoneme timeline.
    if (data?.type === 'live_presence') {
      presence = data;
      return;
    }
    if (!data || data.type !== 'live_cue' || !Number.isFinite(data.id)) return;
    if (active && data.id === 0) return;
    if (lastCue === data.id) return;
    lastCue = data.id;
    active = data.action !== 'end';
    cue = data;
    // Keep gestures on real time even when physics needs short steps on a slow GPU.
    started = performance.now() - (data.offset || 0)*1000;
    variation = Math.sin(data.id*41.73);
    nextBlink = t + (data.lead && !(data.offset > .34) ? .34 : .85) + .08*variation;
    if (!active) { cue = {}; presence = {}; }
  }
  function drive(key, target, speed, dt) {
    state[key] = (state[key] || 0) + (target - (state[key] || 0)) * smooth(speed,dt);
    return state[key];
  }
  function rotate(node,x,y,z,weight,absolute=false) {
    if (!node) return;
    const q = new Q().setFromEuler(new Euler(x,y,z,'YXZ'));
    saved.push([node,node.quaternion.clone()]);
    if (!absolute) q.premultiply(node.quaternion);
    node.quaternion.slerp(q, weight);
  }
  function aim(joint, child, to, weight) {
    const world = joint.getWorldQuaternion(new Q());
    const axis = child.position.clone().normalize().applyQuaternion(world);
    const align = new Q().setFromUnitVectors(axis,to.clone().sub(pos(joint)).normalize());
    const local = joint.parent.getWorldQuaternion(new Q()).invert().multiply(align).multiply(world);
    saved.push([joint,joint.quaternion.clone()]);
    joint.quaternion.slerp(local,weight);
  }
  function armPose(arm, action, beat, phrase, w, dt, vitality, music, accent) {
    const {upper,lower,hand,side,i,axis} = arm;
    const shoulder = pos(upper);
    const sign = i ? -1 : 1;
    const a = shoulder.distanceTo(pos(lower)), b = pos(lower).distanceTo(pos(hand)), reach = a + b;
    if (reach < .001) return;
    const wave = Math.sin(beat*8.6), sway = Math.sin(t*1.82+i);
    const groove = music*Math.sin(1.75*t+i*.52);
    const tap = accent*(i ? .57 : 1);
    const base = new V(.14 + sway*.018 + groove*.042,-.917 + .014*sway + vitality*.04 + tap*.077,
                       .27 + .015*sway + music*.076 + vitality*.06 + tap*.09);
    const target = base.clone(), direction = new V(.12,-.96,.25), palm = new V(-1,0,.09);
    let curl = .27 - vitality*.10 + groove*.054 + tap*.17, spread = .04, point = false;
    const dominant = variation < -.42 ? 0 : 1;
    const pose = (p, d, n, bend, fan) => {
      target.lerp(new V(...p),phrase);
      direction.lerp(new V(...d),phrase);
      palm.lerp(new V(...n),phrase);
      curl += (bend-curl)*phrase;
      spread += (fan-spread)*phrase;
    };
    if (i === dominant && action === 'wave') {
      pose([.46+.095*wave,.13+.04*Math.cos(beat*8.6),.49],[.12+wave*.64,1,-.05],[.09,0,1],.09,.31);
    } else if (i !== dominant && (action === 'think' || action === 'shy')) {
      if (action === 'shy') {
        pose([.045,-.22+.015*sway,.45],[-.8,.43,-.22],[-.62,.12,-1],.58,.06);
      } else {
        pose([-.017,-.10+.012*sway,.47],[-.48,.93,-.1],[-.7,.1,-.65],.8,.055);
      }
      point = action === 'think';
    } else if (action === 'surprise') {
      pose([.32,-.07+.045*i,.58],[.3,.89,.33],[-.32,0,.9],.14,.26);
    } else if (action === 'laugh' && i === dominant) {
      pose([-.048,.005+.026*Math.sin(beat*11),.46],[-.72,.65,0],[-.52,0,-1],.46,.08);
    } else if (action === 'no' && i === dominant) {
      pose([.24+wave*.075,-.2,.68],[.12,.95,.15],[.05,0,1],.2,.13);
    } else if (action === 'care' || (i !== dominant && action === 'nod')) {
      if (i === dominant || action === 'nod') pose([-.06,-.23,.37],[-.94,.31,-.18],[0,0,-1],.28,.075);
      else pose([.06,-.45,.61],[-.3,.3,.9],[0,1,0],.36,.10);
    } else if (action === 'present' && i === dominant) {
      pose([.37+.06*sway,-.28+.065*Math.sin(beat*4),.64],[.64,.33,.74],[-.1,1,0],.23,.12);
    } else if (action === 'read' && i === 0) {
      pose([.12,-.48,.51],[.22,.35,.9],[-.8,.5,0],.44,.07);
    }
    // The left/right pose is reflected only once. A short arc keeps lifts off the torso.
    target.x *= sign; direction.x *= sign; palm.x *= sign;
    if (!arm.ready) {
      arm.wrist.copy(base); arm.wrist.x *= sign;
      arm.direction.set(.12*sign,-.96,.25); arm.palm.set(-sign,0,.09);
      arm.ready = true;
    }
    arm.wrist.lerp(target,smooth(9.5,dt));
    arm.direction.lerp(direction,smooth(11,dt));
    arm.palm.lerp(palm,smooth(10,dt));
    const delta = arm.wrist.clone().multiplyScalar(reach);
    const d = clamp(delta.length(),Math.abs(a-b)+.001,reach*.983);
    const ray = delta.normalize();
    const along = (a*a-b*b+d*d)/(2*d);
    const pole = new V(.56*sign,-1,-.52);
    pole.addScaledVector(ray,-ray.dot(pole)).normalize();
    const elbow = shoulder.clone().addScaledVector(ray,along).addScaledVector(pole,Math.sqrt(Math.max(0,a*a-along*along)));
    const wrist = shoulder.clone().addScaledVector(ray,d);
    aim(upper,lower,elbow,w);
    aim(lower,hand,wrist,w);
    // Bound wrist flexion relative to the solved forearm.
    const forward = wrist.clone().sub(elbow).normalize();
    const fingers = arm.direction.clone().normalize();
    const angle = forward.angleTo(fingers);
    if (angle > 1.08) fingers.applyAxisAngle(new V().crossVectors(fingers,forward).normalize(),angle-1.08);
    const x = fingers.multiplyScalar(axis), y = arm.palm.clone().negate();
    const z = new V().crossVectors(x,y).normalize();
    if (z.lengthSq() > .9) {
      y.crossVectors(z,x);
      const q = new Q().setFromRotationMatrix(new Matrix4().makeBasis(x,y,z));
      q.premultiply(lower.getWorldQuaternion(new Q()).invert());
      if (!arm.rotation) arm.rotation = q.clone();
      arm.rotation.slerp(q,smooth(14,dt));
      saved.push([hand,hand.quaternion.clone()]);
      hand.quaternion.slerp(arm.rotation,w);
    }
    arm.fingers.forEach((chain,f) => {
      const bend = drive(side+f,point && f===0 ? .09 : curl*(.78+f*.14)+.026*Math.sin(t*2+f),12,dt);
      chain.forEach((node,j) => rotate(node,0,j ? 0 : axis*spread*(1.5-f)*.53,
        -axis*bend*[.88,1.02,.6][j],w,true));
    });
    arm.thumb.forEach((node,j) => rotate(node,.10,-axis*(.14+spread)*.55,-axis*(.12+curl*.33),w,true));
  }

  function update(dt, options={}) {
    if (!options.tracked && (trackedBones.size || trackedFace.size)) releaseTracking(options.lips);
    dt = Math.min(.15,dt);
    t += dt;
    mix += ((active ? 1 : 0)-mix)*smooth(active?6:4,dt);
    expression = {};
    if (mix < .003 || options.tracked) return;
    const elapsed = (performance.now()-started)/1000;
    const lead = cue.lead_seconds ?? (cue.lead ? .63 : 0), beat = Math.max(0,elapsed-lead);
    const duration = cue.duration || 2.4;
    const action = !active ? 'idle' : elapsed < lead ? 'read' : beat < duration ? cue.action : 'idle';
    const reading = action === 'read' || action === 'listen';
    const speaking = cue.voice && elapsed >= lead && beat < duration && active;
    const thinking = action === 'think', pleased = action === 'laugh', happy = pleased || action === 'wave';
    const shy = action === 'shy', surprise = action === 'surprise', gentle = action === 'care';
    const idle = action === 'idle';
    const warmth = drive('warmth',presence.warmth || 0,3,dt);
    const concern = drive('concern',presence.care || 0,4,dt);
    const blush = drive('blush',presence.shy || 0,3,dt);
    const interest = drive('interest',presence.interest || 0,4,dt);
    const vitality = drive('vitality',(presence.energy ?? .36)-.36,3,dt);
    const strength = (energy[action] || .25) * (.96+.06*variation + vitality*.28);
    const pulse = Math.sin(beat*5.3+variation)*.5+.5;
    const track = drive('track',options.level || 0,9,dt);
    const attention = presence.focus || (options.watch ? 'screen' : 'camera');
    const partner = attention === 'partner' && (idle || reading);
    const watch = idle && attention === 'screen';
    const chat = idle && attention === 'chat';
    const music = drive('music',idle && attention === 'music' ? 1 : 0,3,dt);
    const accent = drive('accent',music*clamp(options.accent ?? (.22+.21*Math.sin(t*3.5))),14,dt);
    const phrase = reduced ? 0 : clamp(.96 + vitality*.21 - concern*.13,.78,1) *
      ease((elapsed < lead ? elapsed : beat)/(.38 - vitality*.13)) *
      ease((Math.min(duration, action==='wave'?2.45:3.1)-beat)/.58);
    if (t >= nextLook) {
      nextLook = t+1.15+Math.random()*2.9;
      lookX = (Math.random()-.5)*.52;
      lookY = (Math.random()-.5)*.21;
    }
    if (t >= nextBlink) {
      blinkStart = t;
      nextBlink = t + (Math.random()<.15 ? .32 : 2.3+Math.random()*3.8);
    }
    const phase = (t-blinkStart)/.22;
    const blink = reduced ? 0 : ease(phase/.37)*ease((1-phase)/.63);
    // Eyes settle first. Head and spine follow with progressively slower damping.
    const glance = blush*Math.max(0,Math.sin(t*1.36))*.48;
    const gx = partner ? -.48+lookX*.3 : watch ? -.74+lookX*.6 : reading || chat ? .86+lookX*.4 :
      thinking ? -.64 : shy ? .58 : speaking ? lookX*.22 : lookX*(1-concern*.65)+glance;
    const gy = partner ? .06+lookY*.5 : watch ? .08+lookY : reading || chat ? -.53+Math.sin(t*5)*.045 :
      thinking ? .57 : shy ? -.76 : speaking ? 0 : lookY-glance*.83-music*.24;
    const x = drive('eyesX',gx,25,dt), y = drive('eyesY',gy,21,dt);
    const tilt = (shy ? .21 : thinking ? -.17 : gentle ? .16 : partner ? .12 : reading ? -.09 :
      idle ? .10*concern + .09*blush - .09*interest + .07*music*Math.sin(t*1.75) : 0) + variation*.038;
    const pitch = (action === 'nod' ? -.23*Math.sin(beat*8.2) : pleased ? .06*Math.sin(beat*12) :
      speaking ? .052*Math.sin(beat*5.1+.3) : 0) * phrase;
    const yaw = action==='no' ? .29*Math.sin(beat*8)*phrase : 0;
    const rx = drive('pitch', -y*.18 + pitch + track*.045 + Math.sin(t*1.72)*.023 + accent*.16,9,dt);
    const ry = drive('yaw',x*.27 + yaw,6.4,dt);
    const rz = drive('tilt',tilt + .027*Math.sin(t*.96) + track*.11*Math.sin(t*2.7),5.6,dt);
    const focus = drive('torso',reading || chat ? .095 : shy ? .035 : surprise ? -.09 :
      idle ? .045*concern+.07*interest+(partner || watch ? .045 : 0) : 0,4.2,dt);
    const w = mix * (reduced ? .12 : 1);
    if (!options.busy) {
      rotate(bone('spine'),focus*.5,ry*.14,.025*Math.sin(.9*t)+music*.037*Math.sin(1.75*t-.35),w);
      rotate(bone('chest'),focus*.52+.017*Math.sin(t*2.2)+accent*.05,ry*.28,rz*.22+track*.045*Math.sin(t*2.6),w);
      rotate(bone('neck'),rx*.32,ry*.31,rz*.33,w);
      rotate(bone('head'),rx*.68,ry*.69,rz*.67,w);
      if (!reduced) for (const arm of arms) armPose(arm,action,beat,phrase,w,dt,vitality,music,accent);
    }
    // Direction tags can combine a gesture with a different affect, e.g. a reassuring nod.
    const faces = {
      neutral:[.08,.29,0,0], happy:[.84,.13,.08,.57], relaxed:[.46,.58,-.16,.23],
      sad:[-.45,.44,-.77,0], angry:[-.37,.33,.79,0], surprised:[.05,0,.91,0]
    };
    const target = faces[cue.mood];
    const weight = target && action !== 'idle' && elapsed >= lead ? clamp(cue.weight ?? .75) : 0;
    const affect = (n, value) => value + ((target?.[n] ?? value) - value) * weight;
    const restingSmile = .16 + warmth*.44 + blush*.22 - concern*.32 - interest*.11 + music*.14;
    const restingLids = clamp(.41 + blush*.23 + concern*.09 - vitality*.35 - interest*.19 + music*.13,.12,.72);
    const restingBrow = .04 - concern*.56 + interest*.39 - blush*.21;
    const smile = drive('smile',affect(0,happy ? .83 : shy ? .61 : gentle ? .17 : surprise ? 0 : reading ? .02 : thinking ? -.23 : restingSmile),8,dt);
    const lids = drive('lids',affect(1,surprise ? .01 : shy ? .68 : thinking ? .53 : happy ? .15 : reading ? .33 : restingLids),10,dt);
    const brow = drive('brow',affect(2,surprise ? .82 : gentle ? -.62 : thinking ? -.36 : shy ? -.35 : reading ? .33 : restingBrow),9,dt);
    const laugh = drive('laugh',affect(3,pleased ? .86 : shy ? .32 : happy ? .18 : idle ? warmth*.22 : 0),9,dt);
    const em = vrm.expressionManager;
    const set = (name, value) => {
      if (!em?.getExpression(name)) return;
      // OBS rebuilds the base face every frame. The embedded preview retains weights.
      if (preview) previewWeights.set(name,em.getValue(name) ?? 0);
      em.setValue(name,value);
    };
    if (!shapes.length) {
      set('happy',Math.max(0,smile)*mix*.68);
      set('surprised',surprise ? .64*mix : 0);
    }
    if (preview || active) set('blink',blink*mix);
    if (speaking && !options.lips && !reduced) {
      const v = .18 + .68*Math.abs(Math.sin(beat*14.6)*Math.cos(beat*3.15));
      const pause = (cue.pauses || []).some(p => Math.abs(beat-duration*p)<.085);
      const open = drive('jaw',pause ? .015 : v*ease(beat*9)*ease((duration-beat)*5)*(.6+.27*strength+.13*pulse),22,dt);
      set('aa',open*.78); set('ih',open*(.52-.46*pulse)); set('ou',open*.42*pulse);
    } else if (!options.lips && preview) {
      set('aa',0); set('ih',0); set('ou',0);
    }
    expression = {
      eyelid_down:lids*(1-blink),eye_happy:Math.min(.42,laugh)*(1-blink),'笑い':Math.max(0,laugh-.42)*(1-blink),
      eye_look_L:Math.max(0,-x)*.33,eye_look_R:Math.max(0,x)*.33,
      eye_look_up_1:Math.max(0,y)*.24,eye_look_down:Math.max(0,-y)*.28,
      '真面目':Math.max(0,brow),'怒り':Math.max(0,brow)*.24,'悲しい':Math.max(0,-brow),
      'ω□':Math.max(0,smile)*.64,'ω':Math.max(0,smile)*.48,'mouth_Λ_2':Math.max(0,-smile)
    };
  }
  // Apply unique Chocolat morphs after the VRM expression manager, without accumulating.
  function finish() {
    for (const mesh of shapes) {
      for (const [name, weight] of Object.entries(expression)) {
        const i = mesh.morphTargetDictionary[name];
        if (i == null) continue;
        const before = mesh.morphTargetInfluences[i];
        faceSaved.push([mesh,i,before]);
        mesh.morphTargetInfluences[i] = Math.max(before,weight*mix);
      }
    }
  }
  return {restore,accept,update,finish,trackBone,trackFace};
}

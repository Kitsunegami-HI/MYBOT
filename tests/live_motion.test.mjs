// Run offline with node --test tests/live_motion.test.mjs
import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from '../static/vendor/three/three.module.js';
import {createLiveMotion} from '../static/ui/live-motion.js';

function studio(t) {
  let ms = 0;
  t.mock.method(performance, 'now', () => ms);
  const original = globalThis.matchMedia;
  globalThis.matchMedia = () => ({matches:false});
  t.after(() => {
    if (original === undefined) delete globalThis.matchMedia;
    else globalThis.matchMedia = original;
  });
  const scene = new THREE.Group();
  const face = new THREE.Object3D();
  face.morphTargetDictionary = {eyelid_down:0, 'ω':1, eye_look_L:2, eye_look_R:3};
  face.morphTargetInfluences = [.01, .01, 0, 0];
  scene.add(face);
  const bones = {};
  function bone(name, parent, x) {
    const node = bones[name] = new THREE.Bone();
    node.position.x = x;
    parent.add(node);
    return node;
  }
  bone('head', scene, 0);
  const upper = bone('leftUpperArm', scene, .16);
  const lower = bone('leftLowerArm', upper, .25);
  const wrist = bone('leftHand', lower, .23);
  bone('leftIndexProximal', wrist, .06);
  const mouth = {};
  const rig = createLiveMotion({
    scene, humanoid:{getNormalizedBoneNode:name => bones[name]},
    expressionManager:{getExpression:() => true, getValue:name => mouth[name],
      setValue:(name,v) => {mouth[name] = v;}}
  }, THREE, true);
  function frame(elapsed, options) {
    ms += elapsed;
    rig.restore();
    rig.update(Math.min(elapsed/1000, .05), options);
    rig.finish();
  }
  return {rig, frame, mouth, bones, values:face.morphTargetInfluences};
}

const cue = {type:'live_cue', id:9, action:'shy', voice:true, duration:2.2, lead_seconds:.63};

test('long frame gaps do not stretch the reading lead or speech', t => {
  const {rig, frame, mouth} = studio(t);
  rig.accept(cue);
  frame(50);
  assert.equal(mouth.aa, 0);
  frame(900);
  assert.ok(mouth.aa > 0);
  rig.accept({type:'live_presence', focus:'camera', shy:.8});
  rig.accept({...cue}); // The dashboard can poll the same cue received by WebSocket.
  frame(2050);
  assert.equal(mouth.aa, 0);
});

test('rejoining midway skips the lead and plays only the remaining speech', t => {
  const {rig, frame, mouth} = studio(t);
  rig.accept({...cue, offset:2.5});
  frame(50);
  assert.ok(mouth.aa > 0);
  frame(400);
  assert.equal(mouth.aa, 0);
});

test('attention moves the eyes between comments and partner without a new cue', t => {
  const {rig, frame, values} = studio(t);
  rig.accept({type:'live_cue', id:10, action:'idle'});
  rig.accept({type:'live_presence', focus:'chat'});
  frame(50);
  assert.ok(values[3] > values[2]);
  rig.accept({type:'live_presence', focus:'partner'});
  frame(50);
  frame(50);
  assert.ok(values[2] > values[3]);
});

test('tracking takes over from the fingers, wrist and face without pose buildup', t => {
  const {rig, frame, bones, values} = studio(t);
  const base = [...values];
  rig.accept({...cue, offset:.95});
  for (let i=0; i<10; i++) frame(50);
  assert.ok(values[1] > base[1]);
  for (const name of ['leftHand','leftIndexProximal','head']) {
    assert.ok(bones[name].quaternion.angleTo(new THREE.Quaternion()) > .001, name);
  }
  frame(50, {tracked:true});
  assert.deepEqual(values, base);
  for (const bone of Object.values(bones)) assert.ok(bone.quaternion.equals(new THREE.Quaternion()));
});

test('a tracking packet between render frames keeps its pose and releases synthetic speech', t => {
  const {rig, frame, bones, mouth} = studio(t);
  rig.accept({...cue, offset:1});
  frame(50);
  assert.ok(mouth.aa > 0);
  const incoming = new THREE.Quaternion(.1,-.2,-.3,.9).normalize();
  assert.ok(rig.trackBone(bones.head, [.1,.2,.3,.9]));
  assert.equal(rig.trackBone(bones.head, [NaN,0,0,1]), false);
  mouth.ih = .42;
  frame(50, {tracked:true});
  assert.ok(bones.head.quaternion.equals(incoming));
  assert.equal(mouth.aa, 0);
  assert.equal(mouth.ih, .42);
});

test('ending a tracking stream releases its wink and head tilt even while idle', t => {
  const {rig, frame, bones, mouth} = studio(t);
  const base = bones.head.quaternion.clone();
  for (let i=0; i<3; i++) {
    rig.trackBone(bones.head, [0,0,.21,.9777]);
    rig.trackFace('blinkLeft', .93);
    frame(50, {tracked:true});
  }
  assert.equal(mouth.blinkLeft, .93);
  assert.ok(bones.head.quaternion.angleTo(base) > .4);
  frame(1000);
  assert.equal(mouth.blinkLeft, 0);
  assert.ok(bones.head.quaternion.equals(base));
});

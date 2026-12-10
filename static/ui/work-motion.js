import * as THREE from 'three';

// Procedural two-bone IK adapts the work gesture to the loaded VRM's arm length.
export function createWorkMotion(vrm, height, { reducedMotion = false } = {}) {
  const get = name => vrm.humanoid.getNormalizedBoneNode(name);
  const head = get('head'), chest = get('chest');
  const rest = new Map();
  const arms = ['left', 'right'].map(side => ({ side, upper: get(side + 'UpperArm'), lower: get(side + 'LowerArm'), hand: get(side + 'Hand'), finger: get(side + 'MiddleProximal'), index: get(side + 'IndexProximal') }));
  for (const bone of [head, chest, ...arms.flatMap(a => [a.upper, a.lower, a.hand, a.finger, a.index])]) if (bone) rest.set(bone, bone.quaternion.clone());
  const baseHead = head?.getWorldPosition(new THREE.Vector3()) || new THREE.Vector3();
  let weight = 0, wasWorking = false;
  const axisX = new THREE.Vector3(1, 0, 0), axisZ = new THREE.Vector3(0, 0, 1);
  function aim(bone, child, target) {
    if (!bone || !child) return;
    bone.updateWorldMatrix(true, true);
    const origin = bone.getWorldPosition(new THREE.Vector3());
    const current = child.getWorldPosition(new THREE.Vector3()).sub(origin);
    const desired = target.clone().sub(origin);
    if (current.lengthSq() < 1e-10 || desired.lengthSq() < 1e-10) return;
    const rotation = new THREE.Quaternion().setFromUnitVectors(current.normalize(), desired.normalize());
    const world = bone.getWorldQuaternion(new THREE.Quaternion()).premultiply(rotation);
    const parent = bone.parent?.getWorldQuaternion(new THREE.Quaternion()) || new THREE.Quaternion();
    bone.quaternion.copy(parent.invert().multiply(world)); bone.updateWorldMatrix(true, true);
  }
  function solve(arm, target, pole) {
    const { upper, lower, hand } = arm;
    upper.updateWorldMatrix(true, true);
    const a = upper.getWorldPosition(new THREE.Vector3()), b = lower.getWorldPosition(new THREE.Vector3()), c = hand.getWorldPosition(new THREE.Vector3());
    const l1 = a.distanceTo(b), l2 = b.distanceTo(c), direction = target.clone().sub(a);
    const distance = Math.max(.0001, Math.min(direction.length(), (l1 + l2) * .985)); direction.normalize();
    const perpendicular = pole.clone().sub(a); perpendicular.addScaledVector(direction, -perpendicular.dot(direction));
    if (perpendicular.lengthSq() < .000001) perpendicular.set(1, 0, 0); perpendicular.normalize();
    const along = (l1 * l1 - l2 * l2 + distance * distance) / (2 * distance);
    const bend = Math.sqrt(Math.max(0, l1 * l1 - along * along));
    const elbow = a.clone().addScaledVector(direction, along).addScaledVector(perpendicular, bend);
    aim(upper, lower, elbow); aim(lower, hand, a.addScaledVector(direction, distance));
    const fingerTarget = hand.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0, -.075 * height, .08 * height));
    aim(hand, arm.finger || arm.index, fingerTarget);
  }
  return {
    update(delta, time, activity, enabled = true) {
      if (!enabled) return;
      const working = activity !== 'idle';
      weight = reducedMotion ? Number(working) : THREE.MathUtils.damp(weight, Number(working), 5, delta);
      if (!working && weight < .001) {
        if (wasWorking) for (const [bone, quaternion] of rest) bone.quaternion.copy(quaternion);
        wasWorking = false; return;
      }
      wasWorking = true;
      const typing = activity === 'typing';
      const oscillate = reducedMotion ? 0 : Math.sin(time * .85);
      if (chest) chest.quaternion.copy(rest.get(chest)).multiply(new THREE.Quaternion().setFromAxisAngle(axisX, .035 * weight));
      if (head) {
        head.quaternion.copy(rest.get(head)).multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(.12 * weight + oscillate * .008 * weight, (typing ? .015 : .07) * oscillate * weight, 0)));
      }
      for (const arm of arms) {
        if (!arm.upper || !arm.lower || !arm.hand) continue;
        for (const bone of [arm.upper, arm.lower, arm.hand, arm.finger, arm.index]) if (bone) bone.quaternion.copy(rest.get(bone));
        arm.upper.updateWorldMatrix(true, true);
        const sign = arm.upper.getWorldPosition(new THREE.Vector3()).x >= 0 ? 1 : -1;
        const phase = reducedMotion ? 0 : Math.sin(time * (typing ? 8 : 1.2) + sign * 1.5);
        const target = new THREE.Vector3(sign * height * (.115 + (typing ? phase * .008 : 0)), height * (.67 + (typing ? phase * .007 : .015)), baseHead.z + height * (.20 + (typing ? phase * .003 : 0)));
        const pole = new THREE.Vector3(sign * height * .27, height * .70, baseHead.z + height * .08);
        solve(arm, target, pole);
        for (const bone of [arm.upper, arm.lower, arm.hand]) bone.quaternion.slerpQuaternions(rest.get(bone), bone.quaternion.clone(), weight);
        if (typing && !reducedMotion) {
          if (arm.index) arm.index.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(axisZ, sign * phase * .09 * weight));
          if (arm.finger) arm.finger.quaternion.multiply(new THREE.Quaternion().setFromAxisAngle(axisZ, -sign * phase * .06 * weight));
        }
      }
    },
    get weight() { return weight; },
  };
}

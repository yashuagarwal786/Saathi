import { Canvas, useFrame } from '@react-three/fiber'
import { Float, MeshTransmissionMaterial, RoundedBox, Sparkles } from '@react-three/drei'
import { useRef } from 'react'
import * as THREE from 'three'

function OrbitalPaper() {
  const group = useRef<THREE.Group>(null)
  const coin = useRef<THREE.Mesh>(null)
  useFrame((state, delta) => {
    if (group.current) {
      group.current.rotation.y += delta * 0.18
      group.current.rotation.x = Math.sin(state.clock.elapsedTime * 0.22) * 0.1
    }
    if (coin.current) coin.current.rotation.y += delta * 0.24
  })
  return (
    <group ref={group} rotation={[0.06, -0.3, -0.08]}>
      <Float speed={1.4} rotationIntensity={0.12} floatIntensity={0.52}>
        <group position={[0.12, 0, 0]} rotation={[0, -0.05, -0.05]}>
          <RoundedBox args={[2.85, 3.65, 0.16]} radius={0.12} smoothness={5}>
            <meshStandardMaterial color="#fffef8" roughness={0.62} metalness={0.02} />
          </RoundedBox>
          <mesh position={[-0.84, 1.36, 0.105]}><circleGeometry args={[0.105, 32]} /><meshBasicMaterial color="#187b57" /></mesh>
          <mesh position={[0.84, 1.36, 0.105]}><circleGeometry args={[0.105, 32]} /><meshBasicMaterial color="#e7b952" /></mesh>
          <mesh position={[0, 1.36, 0.105]}><circleGeometry args={[0.105, 32]} /><meshBasicMaterial color="#ce6b55" /></mesh>
          {[-0.92, -0.62, -0.32, -0.02].map((y, i) => <mesh key={y} position={[-0.36, y, 0.105]}><planeGeometry args={[1.15 - (i % 2) * 0.22, 0.045]} /><meshBasicMaterial color={i === 1 ? '#c0d79b' : '#d9ded3'} /></mesh>)}
          <mesh position={[-0.76, -0.62, 0.11]}><circleGeometry args={[0.09, 32]} /><meshBasicMaterial color="#d9dfd1" /></mesh>
          <mesh position={[-0.76, -0.92, 0.11]}><circleGeometry args={[0.09, 32]} /><meshBasicMaterial color="#d9dfd1" /></mesh>
          <mesh position={[-0.34, -0.62, 0.11]}><planeGeometry args={[1.12, 0.05]} /><meshBasicMaterial color="#d9ded3" /></mesh>
          <mesh position={[-0.34, -0.92, 0.11]}><planeGeometry args={[1.12, 0.05]} /><meshBasicMaterial color="#d9ded3" /></mesh>
        </group>
        <mesh ref={coin} position={[1.34, 0.5, 0.34]} rotation={[0.25, 0, -0.18]}>
          <cylinderGeometry args={[0.46, 0.46, 0.12, 64]} />
          <meshStandardMaterial color="#e8b85a" metalness={0.78} roughness={0.23} />
        </mesh>
        <mesh position={[-1.26, -0.65, 0.45]} rotation={[0.25, 0.4, 0.15]}>
          <icosahedronGeometry args={[0.39, 1]} />
          <MeshTransmissionMaterial color="#d0e0b7" transmission={0.9} thickness={0.35} roughness={0.2} ior={1.4} chromaticAberration={0.07} />
        </mesh>
        <mesh position={[1.29, -1.22, -0.12]} rotation={[0.08, 0.2, 0.2]}>
          <torusGeometry args={[0.33, 0.1, 24, 64]} />
          <meshStandardMaterial color="#df8a6c" metalness={0.28} roughness={0.32} />
        </mesh>
      </Float>
      <Sparkles count={24} scale={5} size={2.4} speed={0.3} opacity={0.55} color="#76a86e" />
    </group>
  )
}

export default function ThreeScene() {
  return <Canvas camera={{ position: [0, 0, 7], fov: 34 }} dpr={[1, 1.6]} gl={{ alpha: true, antialias: true }}>
    <ambientLight intensity={2.2} />
    <directionalLight position={[3, 5, 5]} intensity={3.2} color="#fff5dc" />
    <pointLight position={[-4, -2, 3]} intensity={15} color="#bbd8ad" />
    <OrbitalPaper />
  </Canvas>
}

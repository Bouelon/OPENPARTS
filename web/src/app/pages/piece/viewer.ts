import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  afterNextRender,
  computed,
  inject,
  input,
  signal,
  viewChild,
} from '@angular/core';

import { Icon } from '../../shared/icon';

type ViewerState = 'idle' | 'loading' | 'ready' | 'error';

interface Scene {
  reset(): void;
  dispose(): void;
}

/**
 * Visionneuse 3D d'un STL (three.js), chargée uniquement dans le navigateur.
 * Le rendu serveur et les navigateurs sans WebGL affichent la vignette.
 */
@Component({
  selector: 'op-viewer',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styleUrl: './viewer.scss',
  template: `
    <figure class="viewer" [class.is-ready]="state() === 'ready'">
      <div class="viewer__stage" #stage>
        @if (thumbnailUrl(); as src) {
          <img class="viewer__poster" [src]="src" [alt]="posterAlt()" width="512" height="512" />
        }
        @if (state() === 'loading') {
          <span class="viewer__status badge badge--neutral" i18n="@@viewer.loading">Chargement du modèle 3D…</span>
        }
      </div>
      <figcaption class="viewer__caption">
        @if (state() === 'ready') {
          <span class="muted" i18n="@@viewer.controls-help">Glissez pour tourner, molette ou pincement pour zoomer, flèches du clavier pour déplacer.</span>
          <button type="button" class="button viewer__reset" (click)="reset()" i18n="@@viewer.reset">
            <op-icon name="reset" /> Recentrer
          </button>
        } @else if (state() === 'error') {
          <span class="muted" i18n="@@viewer.unavailable">Aperçu 3D indisponible : vignette affichée.</span>
        } @else {
          <span class="muted" i18n="@@viewer.preview-of">Aperçu de {{ name() }}</span>
        }
      </figcaption>
    </figure>
  `,
})
export class Viewer {
  readonly stlUrl = input<string | null>(null);
  readonly thumbnailUrl = input<string | null>(null);
  readonly name = input.required<string>();

  protected readonly state = signal<ViewerState>('idle');
  /** Texte de remplacement de la vignette. */
  protected readonly posterAlt = computed(() => $localize`:@@viewer.poster-alt:Vignette de ${this.name()}:name:`);
  private readonly stage = viewChild.required<ElementRef<HTMLDivElement>>('stage');
  private scene: Scene | null = null;

  constructor() {
    const destroyRef = inject(DestroyRef);
    let destroyed = false;
    destroyRef.onDestroy(() => {
      destroyed = true;
      this.scene?.dispose();
    });

    afterNextRender(() => {
      const url = this.stlUrl();
      if (!url || !webglAvailable()) {
        this.state.set(url ? 'error' : 'idle');
        return;
      }
      this.state.set('loading');
      createScene(this.stage().nativeElement, url, this.name())
        .then((scene) => {
          if (destroyed) {
            scene.dispose();
            return;
          }
          this.scene = scene;
          this.state.set('ready');
        })
        .catch(() => {
          if (!destroyed) {
            this.state.set('error');
          }
        });
    });
  }

  protected reset(): void {
    this.scene?.reset();
  }
}

function webglAvailable(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'));
  } catch {
    return false;
  }
}

/** Construit la scène : le modèle centré, posé sur un plateau quadrillé (1 case = 10 mm). */
async function createScene(host: HTMLElement, url: string, name: string): Promise<Scene> {
  const [THREE, { STLLoader }, { OrbitControls }] = await Promise.all([
    import('three'),
    import('three/examples/jsm/loaders/STLLoader.js'),
    import('three/examples/jsm/controls/OrbitControls.js'),
  ]);

  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`STL : HTTP ${response.status}`);
  }
  const geometry = new STLLoader().parse(await response.arrayBuffer());
  geometry.computeBoundingBox();
  const box = geometry.boundingBox ?? new THREE.Box3();
  const size = box.getSize(new THREE.Vector3());
  // Pièce centrée en X et Y, posée sur le plateau (Z = 0). Repère OpenSCAD : Z vers le haut.
  geometry.translate(-(box.min.x + size.x / 2), -(box.min.y + size.y / 2), -box.min.z);
  geometry.computeVertexNormals();

  const styles = getComputedStyle(host);
  const colour = (token: string, fallback: string): string =>
    styles.getPropertyValue(token).trim() || fallback;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(colour('--viewer-bg', '#eef1f4'));

  const material = new THREE.MeshStandardMaterial({
    color: new THREE.Color(colour('--model', '#4a78b8')),
    roughness: 0.55,
    metalness: 0.05,
  });
  const mesh = new THREE.Mesh(geometry, material);
  scene.add(mesh);

  const extent = Math.max(size.x, size.y, size.z, 1);
  const plate = Math.ceil((Math.max(size.x, size.y) * 1.6) / 10) * 10 || 100;
  const grid = new THREE.GridHelper(
    plate,
    plate / 10,
    new THREE.Color(colour('--border-strong', '#b9c1cb')),
    new THREE.Color(colour('--border', '#d9dee4')),
  );
  grid.rotation.x = Math.PI / 2; // plan XY
  scene.add(grid);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a94a0, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 2.2);
  sun.position.set(extent, -extent * 1.5, extent * 2);
  scene.add(sun);

  const camera = new THREE.PerspectiveCamera(35, 1, extent / 100, extent * 100);
  camera.up.set(0, 0, 1);

  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const canvas = renderer.domElement;
  canvas.classList.add('viewer__canvas');
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', $localize`:@@viewer.canvas-label:Modèle 3D de ${name}:name:, manipulable`);
  host.appendChild(canvas);

  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.listenToKeyEvents(canvas);
  controls.keyPanSpeed = extent / 4;

  const target = new THREE.Vector3(0, 0, size.z / 2);
  // La sphère englobante remplit environ 70 % de la hauteur de la scène.
  const radius = Math.max(size.length() / 2, 1);
  const direction = new THREE.Vector3(0.8, -1, 0.7).normalize();
  const home = (): void => {
    const halfFov = THREE.MathUtils.degToRad(camera.fov / 2);
    const distance = radius / Math.sin(halfFov) / 0.7;
    camera.position.copy(target).addScaledVector(direction, distance);
    controls.target.copy(target);
    controls.update();
  };
  home();

  const resize = (): void => {
    const width = host.clientWidth;
    const height = host.clientHeight;
    if (width === 0 || height === 0) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  };
  resize();
  const observer = new ResizeObserver(resize);
  observer.observe(host);

  // Rendu à la demande : rien ne tourne quand l'utilisateur ne touche à rien.
  let frame = 0;
  const render = (): void => {
    frame = 0;
    if (controls.update()) {
      frame = requestAnimationFrame(render);
    }
    renderer.render(scene, camera);
  };
  const requestRender = (): void => {
    if (!frame) frame = requestAnimationFrame(render);
  };
  controls.addEventListener('change', requestRender);
  requestRender();

  return {
    reset: () => {
      home();
      requestRender();
    },
    dispose: () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      geometry.dispose();
      material.dispose();
      grid.geometry.dispose();
      (grid.material as { dispose(): void }).dispose();
      renderer.dispose();
      canvas.remove();
    },
  };
}

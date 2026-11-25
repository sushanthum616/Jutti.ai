import { JuttiRoot } from '../components/JuttiRoot';
import './uikit.css';
import {
  KitButtons,
  KitChips,
  KitGlass,
  KitLogos,
  KitRail,
} from './KitPrimitives';
import {
  KitControlCenter,
  KitFeedback,
  KitFields,
  KitSegmented,
} from './KitControls';

/**
 * Dev-only gallery of every JUTTI.AI component and variant on the #EEEEF1 canvas.
 * Used for screenshot checks against the design files (route: /ui-kit, DEV builds only).
 */
export default function UiKitPage() {
  return (
    <JuttiRoot canvas>
      <div className="jt-kit">
        <h1 className="jt-kit__title">JUTTI.AI UI kit</h1>
        <div className="jt-kit__grid">
          <KitRail />
          <div
            className="jt-kit__grid"
            style={{ flex: '999 1 640px', minWidth: 0 }}
          >
            <KitLogos />
            <KitButtons />
            <KitSegmented />
            <KitChips />
            <KitFields />
            <KitFeedback />
            <KitControlCenter />
            <KitGlass />
          </div>
        </div>
      </div>
    </JuttiRoot>
  );
}

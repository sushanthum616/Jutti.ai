/**
 * JUTTI.AI design system (Phase 1 foundation).
 * Wrap every JUTTI screen in <JuttiRoot> so the legacy global CSS cannot leak in.
 */
import './styles';

export { JuttiRoot, type JuttiRootProps } from './components/JuttiRoot';
export {
  Logo,
  LOGO_PATH,
  type LogoProps,
  type LogoSize,
} from './components/Logo';
export {
  GlassPanel,
  type GlassPanelProps,
  type GlassVariant,
  type GlassRadius,
  type GlassEntrance,
} from './components/GlassPanel';
export {
  Button,
  IconButton,
  type ButtonProps,
  type ButtonVariant,
  type ButtonSize,
  type IconButtonProps,
  type IconButtonVariant,
} from './components/Button';
export { Input, type InputProps, type InputVariant } from './components/Input';
export {
  SegmentedControl,
  type SegmentedControlProps,
  type SegmentOption,
  type SegmentedTone,
} from './components/SegmentedControl';
export {
  ThinkingDots,
  type ThinkingDotsProps,
} from './components/ThinkingDots';
export { Toast, type ToastProps, type ToastTone } from './components/Toast';
export {
  StatusChip,
  SourceChip,
  SyncChip,
  type ChipTone,
  type StatusChipProps,
  type SourceChipProps,
  type SyncChipProps,
} from './components/Chip';
export {
  NavRail,
  type NavRailItem,
  type NavRailProps,
} from './components/NavRail';

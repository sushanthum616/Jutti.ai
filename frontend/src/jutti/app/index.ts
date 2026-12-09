/**
 * JUTTI.AI app building blocks: shell pieces (tab bar, More sheet, headers) and the
 * shared page blocks (Panel, KPI tiles, briefing slab, recommendation card, sheets,
 * date-range picker). See README.md in this folder for props and examples.
 */
import '../styles';
import './layout.css';

export {
  APP_PAGES,
  ICONS,
  ACCOUNT_PATH,
  activePageKey,
  activePhoneTab,
  type AppPage,
  type PageKey,
  type PhoneTab,
} from './nav';
export { Icon, type IconProps } from './Icon';
export { RouterAnchor, type RouterAnchorProps } from './RouterAnchor';
export { useMediaQuery, useIsPhone, PHONE_QUERY } from './useMediaQuery';
export {
  orgIdentity,
  useOrgIdentity,
  type OrgIdentity,
  type OrgInputs,
} from './org';
export { Sheet, SheetModule, type SheetProps, type SheetTone } from './Sheet';
export { MoreSheet, type MoreSheetProps } from './MoreSheet';
export {
  PhoneTabBar,
  DEFAULT_ALERT_BADGE,
  type PhoneTabBarProps,
} from './PhoneTabBar';
export {
  PageHeader,
  PhoneHeader,
  PhoneHeaderButton,
  PillRow,
  Pill,
  type PageHeaderProps,
  type PhoneHeaderProps,
  type PhoneHeaderButtonProps,
  type PillRowProps,
  type PillProps,
} from './PageHeader';
export {
  NotificationBell,
  DEMO_NOTIFICATIONS,
  defaultNotifications,
  type NotificationBellProps,
  type NotificationItem,
  type NotificationTone,
} from './NotificationBell';
export {
  presentInboxItem,
  type InboxTone,
  type PresentedInboxItem,
} from './inboxModel';
export {
  Panel,
  KpiTile,
  KpiGrid,
  BriefingSlab,
  SlabHighlight,
  SlabButton,
  RecommendationCard,
  type PanelProps,
  type KpiTileProps,
  type BriefingSlabProps,
  type RecommendationCardProps,
  type RecommendationAction,
} from './cards';
export { StackedList, StackedRow } from './StackedRows';
export { DateRangePicker, type DateRangePickerProps } from './DateRangePicker';
export {
  useDateRangePicker,
  type DateRangePickerState,
  type UseDateRangePickerOptions,
} from './useDateRangePicker';
export {
  defaultRange,
  presetDefs,
  rangeText,
  type CompareMode,
  type DateRangeValue,
} from './dateRange';
export { AppLoading, AppCrash, NotFoundView } from './AppStates';

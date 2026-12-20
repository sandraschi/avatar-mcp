import {
    LayoutDashboard,
    Bot,
    Gamepad2,
    Settings,
    Activity,
    Wrench,
    Video,
    Database,
    Layers,
    Globe,
    Smile,
    Music,
    Clapperboard,
    Boxes,
    Brain,
    Infinity as InfinityIcon,
    HelpCircle,
    Grid,
    ListTodo,
    GitBranch,
    ScrollText,
    PersonStanding,
    type LucideIcon,
} from 'lucide-react';

export interface NavItem {
    href: string;
    label: string;
    icon: LucideIcon;
}

/** Every page in the app. The sidebar renders this list; the top bar reads page titles from it. */
export const NAV_ITEMS: NavItem[] = [
    { href: '/avatar', label: 'Avatar', icon: PersonStanding },
    { href: '/', label: 'Overview', icon: LayoutDashboard },
    { href: '/control', label: 'Control Center', icon: Gamepad2 },
    { href: '/animation', label: 'Animation', icon: Clapperboard },
    { href: '/emotion', label: 'Emotion', icon: Smile },
    { href: '/audio', label: 'Audio', icon: Music },
    { href: '/registry', label: 'Avatar Registry', icon: Database },
    { href: '/unity', label: 'Unity Bridge', icon: Layers },
    { href: '/vrchat', label: 'VRChat OSC', icon: Globe },
    { href: '/visualizer', label: 'Visualizer', icon: Video },
    { href: '/tools', label: 'Tools Hub', icon: Wrench },
    { href: '/pipeline', label: 'Creative Pipeline', icon: GitBranch },
    { href: '/workflow', label: 'Workflow', icon: ListTodo },
    { href: '/status', label: 'Status', icon: Activity },
    { href: '/apps', label: 'App Hub', icon: Grid },
    { href: '/chat', label: 'AI Command', icon: Bot },
    { href: '/help', label: 'Help', icon: HelpCircle },
    { href: '/intelligence', label: 'Intelligence Hub', icon: Brain },
    { href: '/artifacts', label: 'Artifact Pipeline', icon: Boxes },
    { href: '/loops', label: 'Agent Loops', icon: InfinityIcon },
    { href: '/settings', label: 'Settings', icon: Settings },
    { href: '/logging', label: 'Logging', icon: ScrollText },
];

export function pageTitle(pathname: string): string {
    return NAV_ITEMS.find((item) => item.href === pathname)?.label ?? 'Avatar-MCP';
}

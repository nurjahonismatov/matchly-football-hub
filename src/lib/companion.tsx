import { Link } from '@tanstack/react-router';
import { ArrowUpRight, Bell, CalendarDays, CircleHelp, Heart, Radio, ShieldCheck, Trophy, Zap, ChartNoAxesCombined } from 'lucide-react';

export const sections = [
  { id: 'matches', name: 'Matches', icon: CalendarDays },
  { id: 'live', name: 'Live scores', icon: Radio },
  { id: 'favorites', name: 'Favorite clubs', icon: Heart },
  { id: 'leagues', name: 'Leagues & countries', icon: Trophy },
  { id: 'predictions', name: 'Predictions', icon: ChartNoAxesCombined },
  { id: 'notifications', name: 'Notifications', icon: Bell },
];
export function Brand() {
  return <Link to="/" className="brand" aria-label="MATCHLY home"><span className="brand-mark">M<span>↗</span></span><span>MATCHLY<span className="brand-caption">FOOTBALL. CONNECTED.</span></span></Link>;
}
export function Sidebar({ active = 'matches' }: { active?: string }) {
  return <aside className="sidebar"><Brand /><div className="sidebar-label">YOUR FOOTBALL</div><nav aria-label="Main navigation">{sections.map(({id,name,icon: Icon}) => <Link key={id} to="/" search={{section:id}} className={`nav-item ${active === id ? 'active' : ''}`}><Icon size={19}/>{name}{id === 'live' && <span className="live-dot"/>}</Link>)}</nav><div className="sidebar-label tools-label">MATCHLY TOOLS</div><Link to="/setup" className={`nav-item ${active === 'setup' ? 'active' : ''}`}><Zap size={19}/>Setup guide<ArrowUpRight size={14}/></Link><div className="sidebar-bottom"><div className="side-card"><ShieldCheck size={23}/><h3>Real football. Real data.</h3><p>Powered by API-Football.<br/>No made-up scores. Ever.</p><Link to="/setup">Explore the setup <ArrowUpRight size={14}/></Link></div><div className="sidebar-foot"><CircleHelp size={16}/>Your football companion<span>v1.0</span></div></div></aside>;
}
export function PageHeader({title}: {title:string}) {
 return <header className="page-header"><div className="breadcrumb">Workspace <span>/</span> <strong>{title}</strong></div><div className="header-right"><span className="preview-badge">WEB COMPANION</span><span className="avatar">M</span></div></header>;
}

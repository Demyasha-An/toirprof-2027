import { NavLink } from 'react-router-dom';

import { Icon } from '@/components/ui/Icon';
import { NAV_ITEMS } from '@/lib/constants';
import { initials, shortName } from '@/lib/format';
import { useAuth, isAdmin } from '@/store/auth';
import { toggleSidebar, useSidebarCollapsed } from '@/store/ui';

import { Logo } from './Logo';

import styles from './Sidebar.module.css';

interface SidebarProps {
  mobileOpen: boolean;
  onNavigate: () => void;
  onClose: () => void;
}

/** Сворачиваемое боковое меню: 8 разделов, активный пункт подсвечен. */
export function Sidebar({ mobileOpen, onNavigate, onClose }: SidebarProps): JSX.Element {
  const collapsed = useSidebarCollapsed();
  const { user } = useAuth();

  return (
    <aside
      className={[styles.sidebar, collapsed ? styles.collapsed : ''].filter(Boolean).join(' ')}
      data-open={mobileOpen ? 'true' : 'false'}
      aria-label="Главное меню"
    >
      <div className={styles.brand}>
        <NavLink to="/" className={styles.brandLink} onClick={onNavigate} title="ТОиР-Проф — на дашборд">
          <Logo size={30} compact={collapsed} />
        </NavLink>
        <button
          type="button"
          className={styles.collapseButton}
          onClick={toggleSidebar}
          aria-label={collapsed ? 'Развернуть меню' : 'Свернуть меню'}
          title={collapsed ? 'Развернуть меню' : 'Свернуть меню'}
        >
          <Icon name={collapsed ? 'chevron-right' : 'chevron-left'} size={15} />
        </button>
        <button
          type="button"
          className={styles.mobileClose}
          onClick={onClose}
          aria-label="Закрыть меню"
        >
          <Icon name="close" size={18} />
        </button>
      </div>

      <nav className={styles.nav}>
        <ul className={styles.list}>
          {NAV_ITEMS.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.end}
                onClick={onNavigate}
                title={collapsed ? item.label : item.hint}
                className={({ isActive }) =>
                  [styles.link, isActive ? styles.active : ''].filter(Boolean).join(' ')
                }
              >
                <span className={styles.linkIcon} aria-hidden="true">
                  <Icon name={item.icon} size={18} />
                </span>
                <span className={styles.linkLabel}>{item.label}</span>
                {item.to === '/users' && !isAdmin(user) && (
                  <span className={styles.linkMeta} title="Доступно только администратору">
                    <Icon name="lock" size={12} />
                  </span>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <div className={styles.footer}>
        <div className={styles.user}>
          <span className={styles.avatar} aria-hidden="true">
            {initials(user?.fullName)}
          </span>
          <span className={styles.userText}>
            <span className={styles.userName}>{shortName(user?.fullName)}</span>
            <span className={styles.userRole}>{user?.roleName ?? '—'}</span>
          </span>
        </div>
        <p className={styles.version}>
          <span>v0.1.0 · W1</span>
          {!collapsed && <span className={styles.versionHint}>REST API</span>}
        </p>
      </div>
    </aside>
  );
}

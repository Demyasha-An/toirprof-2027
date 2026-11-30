import { Link, useLocation } from 'react-router-dom';

import { Icon } from '@/components/ui/Icon';
import { NAV_ITEMS } from '@/lib/constants';

import styles from './Breadcrumbs.module.css';

/** Хлебные крошки по текущему маршруту. */
export function Breadcrumbs(): JSX.Element {
  const { pathname } = useLocation();
  const current = NAV_ITEMS.find((item) => (item.end ? item.to === pathname : pathname.startsWith(item.to)));

  return (
    <nav className={styles.nav} aria-label="Хлебные крошки">
      <ol className={styles.list}>
        <li className={styles.item}>
          <Link to="/" className={styles.link}>
            <Icon name="dashboard" size={13} />
            Главная
          </Link>
        </li>
        {current && current.to !== '/' && (
          <li className={styles.item}>
            <Icon name="chevron-right" size={11} className={styles.sep} />
            <span className={styles.current} aria-current="page">
              {current.label}
            </span>
          </li>
        )}
        {pathname === '/' && (
          <li className={styles.item}>
            <Icon name="chevron-right" size={11} className={styles.sep} />
            <span className={styles.current} aria-current="page">
              Дашборд
            </span>
          </li>
        )}
      </ol>
    </nav>
  );
}

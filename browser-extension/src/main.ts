import { mount } from 'svelte';
import App from './App.svelte';
import { VPSDB_ORIGIN } from './config';

const base = document.createElement('base');
base.href = `${VPSDB_ORIGIN}/`;
base.target = '_blank';
document.head.append(base);

mount(App, { target: document.getElementById('app')! });

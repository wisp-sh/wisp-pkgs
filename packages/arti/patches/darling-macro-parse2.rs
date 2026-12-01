// This is needed for 1.31.0 to keep compiling
extern crate proc_macro;

use darling_core::{derive, Error};
use proc_macro::TokenStream;
// Syn 1 disables parse_macro_input on Wasm. Its proc-macro2 parser is available.
macro_rules! parse_input {
    ($input:expr) => {
        match syn::parse2($input.into()) {
            Ok(input) => input,
            Err(error) => return error.into_compile_error().into(),
        }
    };
}

#[proc_macro_derive(FromMeta, attributes(darling))]
pub fn derive_from_meta(input: TokenStream) -> TokenStream {
    derive::from_meta(&parse_input!(input)).into()
}

#[proc_macro_derive(FromMetaItem, attributes(darling))]
pub fn derive_from_meta_item(_input: TokenStream) -> TokenStream {
    Error::custom("darling::FromMetaItem has been replaced by darling::FromMeta")
        .write_errors()
        .into()
}

#[proc_macro_derive(FromAttributes, attributes(darling))]
pub fn derive_from_attributes(input: TokenStream) -> TokenStream {
    derive::from_attributes(&parse_input!(input)).into()
}

#[proc_macro_derive(FromDeriveInput, attributes(darling))]
pub fn derive_from_input(input: TokenStream) -> TokenStream {
    derive::from_derive_input(&parse_input!(input)).into()
}

#[proc_macro_derive(FromField, attributes(darling))]
pub fn derive_field(input: TokenStream) -> TokenStream {
    derive::from_field(&parse_input!(input)).into()
}

#[proc_macro_derive(FromTypeParam, attributes(darling))]
pub fn derive_type_param(input: TokenStream) -> TokenStream {
    derive::from_type_param(&parse_input!(input)).into()
}

#[proc_macro_derive(FromVariant, attributes(darling))]
pub fn derive_variant(input: TokenStream) -> TokenStream {
    derive::from_variant(&parse_input!(input)).into()
}
